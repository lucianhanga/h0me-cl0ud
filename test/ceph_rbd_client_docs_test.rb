require "minitest/autorun"

class CephRbdClientDocsTest < Minitest::Test
  ROOT = File.expand_path("..", __dir__)
  GUIDE = File.join(ROOT, "docs/ceph-cluster.md")
  COMPUTE = File.join(ROOT, "docs/openstack-compute.md")
  CURRENT = File.join(ROOT, "docs/current-state.md")
  EPICS = File.join(ROOT, "docs/implementation-epics.md")

  def setup
    @guide = File.read(GUIDE)
    @compute = File.read(COMPUTE)
    @current = File.read(CURRENT)
    @epics = File.read(EPICS)
  end

  def test_guarded_client_commands_and_compatibility_are_documented
    ["apply-rbd-client", "check-rbd", "accept-rbd", "client.cmp-01", "aes256k", "rbd-nbd", "debian-20.2.5"].each do |value|
      assert_includes @guide, value
    end
    assert_includes @guide, "profile rbd pool=h0me-ssd"
    assert_includes @guide, "profile rbd pool=h0me-hdd"
    assert_includes @guide, "/etc/ceph/ceph.client.cmp-01.keyring"
    assert_includes @guide, "0600"
    assert_includes @guide, "MDS"
    assert_includes @guide, "CephFS"
  end

  def test_acceptance_and_remaining_boundaries_are_explicit
    ["16 MiB", "checksum", "unmap", "delete", "HEALTH_OK", "ok=19"].each { |value| assert_includes @guide, value }
    ["#98", "#99", "backup", "host failure", "MON quorum loss", "OSD recovery"].each { |value| assert_includes @guide, value }
    assert_includes @guide, "local ephemeral"
    refute_match(/Ceph-backed (?:VMs?|virtual machines)/i, @guide)
    refute_match(/live migration (?:is|was) (?:tested|verified|available)/i, @guide)
    refute_match(/host failure (?:is|was) (?:proven|guaranteed)/i, @guide)
  end

  def test_current_state_distinguishes_client_readiness_from_openstack_integration
    assert_match(/RBD.*(?:validated|ready)|compute-client.*(?:validated|ready)/i, @current)
    assert_match(/OpenStack validated/i, @current)
    assert_match(/no existing-VM migration/i, @current)
    assert_includes @current, "local ephemeral"
    assert_includes @current, "issues/98"
    assert_includes @current, "issues/99"
    assert_includes @epics, "#96"
    assert_includes @epics, "rbd-nbd"
    assert_includes @compute, "local ephemeral"
    assert_includes @compute, "#96"
  end
end
