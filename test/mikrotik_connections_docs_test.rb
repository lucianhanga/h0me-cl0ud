#!/usr/bin/env ruby
require "minitest/autorun"
require "rexml/document"

class MikrotikConnectionsDocsTest < Minitest::Test
  ROOT = File.expand_path("..", __dir__)
  SVG_PATH = File.join(ROOT, "docs/images/mikrotik-switch-connections.svg")
  GUIDE_PATH = File.join(ROOT, "docs/mikrotik-switching.md")
  WIFI_HOSTS = {
    "mgmt-01" => "192.168.1.208",
    "cmp-01" => "192.168.1.202",
    "ceph-01" => "192.168.1.204",
    "ceph-02" => "192.168.1.205",
    "ceph-03" => "192.168.1.207",
  }.freeze

  def setup
    @svg = REXML::Document.new(File.read(SVG_PATH))
    @visible_text = REXML::XPath.match(@svg, "//text").map(&:text).join(" ")
  end

  def test_all_current_ethernet_connections_remain_visible
    %w[mgmt-01 cmp-01 ceph-01 ceph-02 ceph-03].each do |host|
      assert_includes @visible_text, host
    end
    %w[ether1 ether2 ether9 ether17 ether18 ether19 ether24].each do |port|
      assert_includes @visible_text, port
    end
  end

  def test_each_host_has_an_explicit_dashed_wifi_oob_path
    style = REXML::XPath.first(@svg, "//style").text
    assert_match(/\.line-wifi\s*\{[^}]*stroke-dasharray:\s*8 6/, style)

    WIFI_HOSTS.each do |host, address|
      path = REXML::XPath.first(@svg, "//path[@id='wifi-#{host}']")
      refute_nil path, "missing Wi-Fi/OOB path for #{host}"
      assert_equal "line-wifi", path.attributes["class"]
      assert_includes @visible_text, "Wi-Fi/OOB #{address}"
    end
  end

  def test_connection_paths_use_only_right_angle_segments
    paths = connection_paths
    assert_operator paths.length, :>=, 12
    paths.each { |path| parse_connection_path(path.attributes["d"]) }
  end

  def test_connector_labels_have_clear_space
    segments = connection_paths.flat_map { |path| parse_connection_path(path.attributes["d"]) }

    %w[ether1 ether2 ether9 ether17 ether18 ether19 ether24].each do |port|
      label = REXML::XPath.first(@svg, "//text[text()='#{port}']")
      assert label, "missing connector label for #{port}"
      next unless label

      left = label.attributes["x"].to_f - 4
      right = label.attributes["x"].to_f + port.length * 9 + 4
      top = label.attributes["y"].to_f - 19
      bottom = label.attributes["y"].to_f + 6

      segments.each do |(start_x, start_y), (end_x, end_y)|
        intersects = if start_y == end_y
          start_y.between?(top, bottom) && [start_x, end_x].max >= left && [start_x, end_x].min <= right
        else
          start_x.between?(left, right) && [start_y, end_y].max >= top && [start_y, end_y].min <= bottom
        end
        assert !intersects, "#{port} label intersects a connector"
      end
    end
  end

  def test_independent_connection_paths_do_not_intersect
    routed_paths = connection_paths.map do |path|
      [path.attributes["id"] || path.attributes["d"], parse_connection_path(path.attributes["d"])]
    end

    routed_paths.combination(2) do |(first_name, first), (second_name, second)|
      first.each do |first_segment|
        second.each do |second_segment|
          assert !segments_intersect?(first_segment, second_segment), "#{first_name} intersects #{second_name}: #{first_segment.inspect} / #{second_segment.inspect}"
        end
      end
    end
  end

  def test_accessible_descriptions_separate_wifi_from_switch_links
    description = REXML::XPath.first(@svg, "//desc").text
    assert_includes description, "Wi-Fi/OOB"
    assert_includes description, "do not pass through the MikroTik"

    guide = File.read(GUIDE_PATH)
    assert_includes guide, "Host Wi-Fi/OOB paths use the FRITZ!Box directly and do not pass through the MikroTik."
  end

  private

  def connection_paths
    %w[line-oob line-upstream line-host line-wifi].flat_map do |class_name|
      REXML::XPath.match(@svg, "//path[contains(concat(' ', normalize-space(@class), ' '), ' #{class_name} ')]")
    end
  end

  def parse_connection_path(data)
    tokens = data.scan(/[A-Za-z]|-?\d+(?:\.\d+)?/)
    segments = []
    x = y = nil

    until tokens.empty?
      command = tokens.shift
      assert_includes %w[M H V L], command, "non-orthogonal path command in #{data.inspect}"
      case command
      when "M", "L"
        next_x = Float(tokens.shift)
        next_y = Float(tokens.shift)
        if command == "L"
          assert x == next_x || y == next_y, "diagonal segment in #{data.inspect}"
          segments << [[x, y], [next_x, next_y]]
        end
        x, y = next_x, next_y
      when "H"
        next_x = Float(tokens.shift)
        segments << [[x, y], [next_x, y]]
        x = next_x
      when "V"
        next_y = Float(tokens.shift)
        segments << [[x, y], [x, next_y]]
        y = next_y
      end
    end

    segments
  end

  def segments_intersect?(first, second)
    (first_x, first_y), (first_end_x, first_end_y) = first
    (second_x, second_y), (second_end_x, second_end_y) = second
    first_horizontal = first_y == first_end_y
    second_horizontal = second_y == second_end_y

    if first_horizontal && second_horizontal
      first_y == second_y && [first_x, first_end_x].max >= [second_x, second_end_x].min && [first_x, first_end_x].min <= [second_x, second_end_x].max
    elsif !first_horizontal && !second_horizontal
      first_x == second_x && [first_y, first_end_y].max >= [second_y, second_end_y].min && [first_y, first_end_y].min <= [second_y, second_end_y].max
    else
      horizontal, vertical = first_horizontal ? [first, second] : [second, first]
      (horizontal_x, horizontal_y), (horizontal_end_x, _) = horizontal
      (vertical_x, vertical_y), (_, vertical_end_y) = vertical
      vertical_x.between?([horizontal_x, horizontal_end_x].min, [horizontal_x, horizontal_end_x].max) &&
        horizontal_y.between?([vertical_y, vertical_end_y].min, [vertical_y, vertical_end_y].max)
    end
  end
end
