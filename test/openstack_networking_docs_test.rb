#!/usr/bin/env ruby
require "minitest/autorun"
require "rexml/document"

class OpenstackNetworkingDocsTest < Minitest::Test
  ROOT = File.expand_path("..", __dir__)
  SVG = File.join(ROOT, "docs/images/openstack-ip-ranges.svg")
  GUIDE = File.join(ROOT, "docs/openstack-networking.md")

  def setup
    @svg = REXML::Document.new(File.read(SVG))
    @text = REXML::XPath.match(@svg, "//text").map(&:text).join(" ")
    @guide = File.read(GUIDE)
  end

  def test_physical_vlans_and_openstack_ranges_are_visible
    [
      "192.168.1.0/24", "VLAN 10", "192.168.10.0/24", "VLAN 20", "192.168.20.0/24",
      "VLAN 30", "192.168.30.0/24", "VLAN 40", "192.168.40.0/24", "VLAN 50", "192.168.50.0/24",
      "192.168.200.0/24", "192.168.100.0/28", "192.168.100.10", "192.168.100.14",
      "192.168.100.13", "192.168.200.195"
    ].each { |value| assert_includes @text, value }
  end

  def test_public_and_floating_terms_are_distinguished
    ["Floating IP", "OpenStack external", "Internet public", "Not a VLAN", "No Internet public IP"].each do |value|
      assert_includes @text, value
    end
    assert_includes @guide.downcase, "public relative to the tenant"
    assert_includes @guide, "not configured"
  end

  def test_connectors_are_orthogonal
    REXML::XPath.match(@svg, "//path[@data-connector]").each do |path|
      commands = path.attributes["d"].scan(/[A-Za-z]/).uniq
      assert (commands - %w[M H V]).empty?, "non-orthogonal connector: #{path.attributes['d']}"
    end
  end
end
