require "minitest/autorun"
require "json"
require "open3"
require "tmpdir"

class OpenstackCephAcceptanceTest < Minitest::Test
  SCRIPT = File.expand_path("../script/openstack-ceph-acceptance.rb", __dir__)
  CONSTANTS = %i[
    CONFIG_DIR CLOUDS SSH_KEY IMAGE_NAME EXISTING_IMAGE IMAGE_FILE IMAGE_SHA256
    SERVER_NAME VOLUME_NAME MGMT_ADDRESS COMPUTE_ADDRESS RBD_CLIENTS SSH_OPTIONS EXPORTS
  ].freeze

  class Status
    def initialize(success)
      @success = success
    end

    def success?
      @success
    end
  end

  class FakeSsh
    attr_reader :calls, :volume_deletes, :image_deletes, :server_deletes

    def initialize(fail_image_query: false, interrupt_on_console: false)
      @calls = []
      @volume_deletes = 0
      @image_deletes = 0
      @server_deletes = 0
      @image = false
      @server = false
      @volume = false
      @attached = false
      @deleting_reads = 0
      @fail_image_query = fail_image_query
      @interrupt_on_console = interrupt_on_console
    end

    def capture3(*arguments, stdin_data: nil)
      operation = stdin_data.to_s.lines.map(&:strip).find { |line| line.start_with?("openstack ", "rm -f ") }
      @calls << (operation || arguments.last)
      raise Interrupt, "simulated interruption" if @interrupt_on_console && operation&.include?("console log show")
      return openstack(operation) if operation
      return rbd(arguments.last)
    end

    private

    def result(stdout = "", stderr = "", success = true)
      [stdout, stderr, Status.new(success)]
    end

    def missing(type)
      result("", "No #{type} found for disposable\n", false)
    end

    def openstack(command)
      case command
      when /rm -f /
        result
      when /image save /
        result
      when /image show /
        return result("", "authentication failed\n", false) if @fail_image_query
        @image ? result({ id: "image-1", status: "active" }.to_json) : missing("Image")
      when /image create /
        @image = true
        result({ id: "image-1", status: "active" }.to_json)
      when /image delete /
        @image = false
        @image_deletes += 1
        result
      when /server show /
        return missing("Server") unless @server
        result({ id: "server-1", status: "ACTIVE", addresses: { "h0me-tenant" => ["192.168.200.158"] } }.to_json)
      when /server create /
        @server = true
        result({ id: "server-1", status: "ACTIVE", addresses: { "h0me-tenant" => ["192.168.200.158"] } }.to_json)
      when /console log show /
        result("cirros udhcpc lease obtained\n")
      when /server add volume /
        @attached = true
        result
      when /server remove volume /
        @attached = false
        result
      when /server delete /
        @server = false
        @server_deletes += 1
        result
      when /volume show /
        return missing("Volume") unless @volume
        status = if @attached
                   "in-use"
                 elsif @deleting_reads.positive?
                   "deleting"
                 else
                   "available"
                 end
        if status == "deleting"
          if @deleting_reads > 1
            @volume = false
            return missing("Volume")
          end
          @deleting_reads += 1
        end
        result({ id: "volume-1", status: status }.to_json)
      when /volume create /
        @volume = true
        result({ id: "volume-1", status: "available" }.to_json)
      when /volume delete /
        @volume_deletes += 1
        @deleting_reads = 1
        result
      else
        raise "Unexpected OpenStack command: #{command}"
      end
    end

    def rbd(command)
      names = if command.include?("glance_api")
                ["image-1"]
              elsif command.include?("nova_compute")
                ["server-1_disk"]
              elsif command.include?("cinder_volume")
                ["volume-volume-1"]
              else
                raise "Unexpected RBD command: #{command}"
              end
      result(names.to_json)
    end
  end

  def setup
    @directory = Dir.mktmpdir
    @key = File.join(@directory, "key")
    File.write(@key, "test-only\n")
    File.write(File.join(@directory, "clouds.yaml"), <<~YAML)
      clouds:
        kolla-admin:
          auth:
            auth_url: http://192.168.10.11:5000
            username: admin
            password: dummy-password
            project_name: admin
            user_domain_name: Default
            project_domain_name: Default
    YAML
    @environment = {
      "H0ME_OPENSTACK_CONFIG_DIR" => @directory,
      "H0ME_CLOUD_SSH_PRIVATE_KEY" => @key
    }
  end

  def teardown
    CONSTANTS.each { |name| Object.send(:remove_const, name) if Object.const_defined?(name) }
    FileUtils.remove_entry(@directory)
  end

  def run_acceptance(fake)
    previous = @environment.to_h { |key, value| [key, ENV[key]] }
    @environment.each { |key, value| ENV[key] = value }
    Open3.stub :capture3, ->(*arguments, **keywords) { fake.capture3(*arguments, **keywords) } do
      capture_io { yield }
    end
  ensure
    previous.each { |key, value| ENV[key] = value }
  end

  def test_owns_input_image_and_waits_for_volume_delete
    fake = FakeSsh.new
    error = nil
    output = run_acceptance(fake) do
      begin
        load SCRIPT
      rescue SystemExit => exception
        error = exception
      end
    end
    assert_nil error
    input = fake.calls.find { |call| call.include?("image save") }
    assert_includes input, "--file /tmp/h0me-ceph-acceptance-cirros-0.6.3.img"
    assert_includes input, "sha256sum -c -"
    assert_includes fake.calls, "rm -f /tmp/h0me-ceph-acceptance-cirros-0.6.3.img"
    assert_equal 1, fake.volume_deletes
    assert_equal 1, fake.image_deletes
    assert_equal 1, fake.server_deletes
    assert_includes output.join, "PASS: disposable VM, volume, and image cleanup"
  end

  def test_api_errors_are_not_absence
    fake = FakeSsh.new(fail_image_query: true)
    error = nil
    output = run_acceptance(fake) { error = assert_raises(SystemExit) { load SCRIPT } }
    assert_equal 1, error.status
    assert_includes output.join, "authentication failed"
    refute fake.calls.any? { |call| call.include?("image create") }
  end

  def test_interrupt_cleans_up
    fake = FakeSsh.new(interrupt_on_console: true)
    run_acceptance(fake) { assert_raises(Interrupt) { load SCRIPT } }
    assert_equal 1, fake.server_deletes
    assert_equal 1, fake.image_deletes
    assert_includes fake.calls, "rm -f /tmp/h0me-ceph-acceptance-cirros-0.6.3.img"
  end
end
