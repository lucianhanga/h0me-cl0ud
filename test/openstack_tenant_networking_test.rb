#!/usr/bin/env ruby
require "minitest/autorun"
require "rexml/document"

class OpenstackTenantNetworkingTest < Minitest::Test
  ROOT = File.expand_path("..", __dir__)
  HTML = File.join(ROOT, "docs/openstack-tenant-networking.html")
  GUIDE = File.join(ROOT, "docs/openstack-networking.md")

  def setup
    @html = File.read(HTML)
    @css = @js = @html
    @guide = File.read(GUIDE)
  end

  def test_guide_is_self_contained
    assert_includes @html, "<style>"
    assert_includes @html, "<script>"
    refute_match(/<link\b[^>]*rel=["']stylesheet["']/, @html)
    refute_match(/<script\b[^>]*\bsrc\s*=/, @html)
    refute_match(/<(?:img|iframe|link|script)\b[^>]*(?:src|href)=["'](?:https?:)?\/\//, @html)
  end

  def test_external_subnet_diagram_lists_every_address_once
    addresses = @html.scan(/<span class="ip [^"]+">\.(\d+)(?:<br>|<\/span>)/).flatten
    assert_equal (0..15).map(&:to_s), addresses
  end

  def test_tenant_allocation_and_current_state_are_explicit
    [
      "192.168.100.10", "192.168.100.14", "192.168.200.195", "192.168.100.13",
      "shared external", "project quota", "router gateway", "hypothetical", "not deployed"
    ].each { |value| assert_includes @html.downcase, value.downcase }
    assert_includes @html, "admin"
    assert_includes @html, "h0me-test-01"
    refute_includes @html.downcase, "tenant a is deployed"
  end

  def test_physical_virtual_and_quota_explanations_exist
    ["Geneve", "VLAN 20", "self-service", "provider", "DHCP", "floating IP", "quota"].each do |value|
      assert_includes @guide, value
    end
    assert_includes @guide, "intro-os-networking.html"
    assert_includes @guide, "ovn/routing.html"
  end

  def test_accessible_interactive_document_and_styles
    assert_includes @html, 'lang="en"'
    assert_includes @html, 'name="viewport"'
    assert_includes @html, 'aria-pressed'
    assert_includes @html, 'tabindex="0"'
    assert_includes @html, "<caption>"
    refute_includes @html, "onclick="
    assert_includes @css, "prefers-color-scheme"
    assert_includes @css, "forced-colors"
    assert_includes @css, "outline"
    assert_includes @css, ".details summary { min-block-size: 44px;"
    refute_includes @css, "opacity: var(--nv-dim)"
  end

  def test_javascript_contains_topic_details_and_no_remote_dependencies
    assert_includes @js, "selectTopic"
    assert_includes @js, "addEventListener"
    assert_includes @js, "tenantA"
    assert_includes @js, "tenantB"
    refute_includes @html, "https://cdn."
    refute_includes @html, "<script src=\"http"
  end
end
