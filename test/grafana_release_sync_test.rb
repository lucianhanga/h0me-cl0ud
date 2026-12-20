#!/usr/bin/env ruby
require "json"
require "minitest/autorun"
require "yaml"

class GrafanaReleaseSyncTest < Minitest::Test
  ROOT = File.expand_path("..", __dir__)
  DASHBOARD_PATH = File.join(ROOT, "ansible/roles/grafana/files/cloud-health.json")
  MANIFEST_PATH = File.join(ROOT, "releases/manifest.yml")
  INVENTORY_PATH = File.join(ROOT, "ansible/inventory/hosts.yml")

  def setup
    @dashboard = JSON.parse(File.read(DASHBOARD_PATH))
    @manifest = YAML.safe_load(File.read(MANIFEST_PATH))
    @inventory = YAML.safe_load(File.read(INVENTORY_PATH))
  end

  def content_panels(dashboard)
    dashboard.fetch("panels", []).flat_map do |panel|
      panel["type"] == "row" ? content_panels(panel) : [panel]
    end
  end

  def test_declared_cloud_release_matches_the_manifest
    panel = content_panels(@dashboard).find { |item| item["title"] == "Declared cloud release" }
    refute_nil panel
    return unless panel

    mappings = panel.dig("fieldConfig", "defaults", "mappings")
    texts = mappings.flat_map { |mapping| mapping.fetch("options", {}).values.map { |option| option["text"] } }
    assert_includes texts, @manifest.dig("release", "version")
  end

  def test_component_table_matches_every_manifest_component
    panel = content_panels(@dashboard).find { |item| item["title"] == "Component inventory and release targets" }
    refute_nil panel
    return unless panel

    content = panel.dig("options", "content").to_s
    rows = content.lines.map do |line|
      next unless line.start_with?("|")
      cells = line.strip.split("|").map(&:strip)[1..]
      next if cells.length != 4 || cells[0] == "Component" || cells[0].start_with?("---")
      cells
    end.compact
    by_name = rows.to_h do |label, version, status, deployment|
      match = /\A.+ \(`([^`]+)`\)\z/.match(label)
      [match&.[](1), [version, status, deployment]]
    end

    @manifest.fetch("components").each do |component|
      row = by_name[component["name"]]
      refute_nil row, "missing component #{component['name']}"
      next unless row

      assert_equal component["version"], row[0]
      assert_equal component["status"].capitalize, row[1]
      expected_deployment = component.fetch("deployed_on", []).empty? ? "None" : component["deployed_on"].join(", ")
      assert_equal expected_deployment, row[2]
    end
    assert_equal @manifest["components"].length, rows.length
  end

  def test_host_choices_match_every_current_inventory_host
    expected = @inventory.dig("all", "children", "current", "hosts").keys.sort
    variable = @dashboard.dig("templating", "list").find { |item| item["name"] == "hostname" }
    refute_nil variable
    return unless variable

    actual = variable.fetch("options", []).map { |option| option["value"] }.sort
    assert_equal expected, actual
  end
end
