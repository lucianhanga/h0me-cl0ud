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

  def test_accessible_descriptions_separate_wifi_from_switch_links
    description = REXML::XPath.first(@svg, "//desc").text
    assert_includes description, "Wi-Fi/OOB"
    assert_includes description, "do not pass through the MikroTik"

    guide = File.read(GUIDE_PATH)
    assert_includes guide, "Host Wi-Fi/OOB paths use the FRITZ!Box directly and do not pass through the MikroTik."
  end
end
