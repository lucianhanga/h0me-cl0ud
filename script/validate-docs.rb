#!/usr/bin/env ruby
require "cgi"
require "rexml/document"
require "uri"

class DocumentationValidator
  def initialize(root)
    @root = File.realpath(root)
    @errors = []
    @link_count = 0
    @headings = {}
  end

  def validate
    markdown_files.each do |path|
      content = File.read(path)
      @headings[path] = heading_anchors(content)
      validate_markdown_links(path, content)
    end
    validate_anchors
    svg_files.each { |path| validate_svg(path) }
    png_files.each { |path| validate_png(path) }
    self
  end

  def success?
    @errors.empty?
  end

  def report
    @errors.each { |error| warn error }
    if success?
      puts "Valid documentation: #{markdown_files.length} Markdown files, #{@link_count} links, #{svg_files.length} SVG assets, #{png_files.length} PNG screenshots."
    else
      warn "Documentation validation failed with #{@errors.length} error#{@errors.length == 1 ? "" : "s"}."
    end
  end

  private

  def markdown_files
    @markdown_files ||= discover("*.md")
  end

  def svg_files
    @svg_files ||= discover("*.svg")
  end

  def png_files
    @png_files ||= discover("*-screenshot.png")
  end

  def discover(extension)
    Dir.chdir(@root) do
      Dir.glob("**/#{extension}").reject do |path|
        path.start_with?(".git/", ".superpowers/", "autoinstall/hosts/")
      end.sort.map { |path| File.join(@root, path) }
    end
  end

  def relative(path)
    path.delete_prefix("#{@root}/")
  end

  def error(path, line, message)
    @errors << "#{relative(path)}:#{line}: #{message}"
  end

  def heading_anchors(content)
    anchors = []
    in_fence = false
    previous = nil
    content.each_line do |line|
      if line.match?(/^\s{0,3}(?:```|~~~)/)
        in_fence = !in_fence
        previous = nil
        next
      end
      next if in_fence
      match = line.match(/^\s{0,3}\#{1,6}\s+(.+?)\s*#*\s*$/)
      if match
        anchors << slug(match[1], anchors)
      elsif previous && line.match?(/^\s{0,3}(?:=+|-+)\s*$/) && !previous.strip.empty? && !previous.match?(/^\s{0,3}\#{1,6}\s+/)
        anchors << slug(previous.strip, anchors)
      end
      previous = line
    end
    anchors
  end

  def slug(heading, existing)
    text = heading.gsub(/!\[([^\]]*)\]\([^)]*\)/, "\\1")
                  .gsub(/\[([^\]]+)\]\([^)]*\)/, "\\1")
                  .gsub(/<[^>]+>/, "")
    text = CGI.unescapeHTML(text).downcase
    base = text.gsub(/[^\p{Alnum}\p{M}\s_-]/u, "").strip.gsub(/\s/, "-")
    candidate = base
    suffix = 0
    while existing.include?(candidate)
      suffix += 1
      candidate = "#{base}-#{suffix}"
    end
    candidate
  end

  def validate_markdown_links(path, content)
    content.each_line.with_index(1) do |line, line_number|
      line.scan(/(!?)\[[^\]]*\]\((<[^>]+>|[^)\s]+)(?:\s+["'][^"']*["'])?\)/) do |image, raw_target|
        target = raw_target.delete_prefix("<").delete_suffix(">")
        @link_count += 1
        resolve_link(path, line_number, target, image: image == "!")
      end
      line.scan(/<img\b[^>]*?\bsrc\s*=\s*(["'])(.*?)\1/i) do |_quote, target|
        @link_count += 1
        resolve_link(path, line_number, target, image: true)
      end
      line.scan(/<source\b[^>]*?\bsrcset\s*=\s*(["'])(.*?)\1/i) do |_quote, srcset|
        srcset.split(",").each do |candidate|
          target = candidate.strip.split(/\s+/, 2).first
          next if target.nil? || target.empty?
          @link_count += 1
          resolve_link(path, line_number, target, image: true)
        end
      end
    end
  end

  def resolve_link(source, line_number, target, image:)
    return if target.empty? || target.start_with?("http://", "https://", "mailto:", "tel:", "//")
    return if target.match?(/\A[a-z][a-z0-9+.-]*:/i)

    path_part, fragment = target.split("#", 2)
    path_part = path_part.to_s.split("?", 2).first.to_s
    decoded_path = URI::DEFAULT_PARSER.unescape(path_part)
    destination = decoded_path.empty? ? source : File.expand_path(decoded_path, File.dirname(source))
    unless destination == @root || destination.start_with?("#{@root}/")
      error(source, line_number, "local target leaves repository root")
      return
    end
    unless File.exist?(destination)
      error(source, line_number, "missing local target")
      return
    end
    if image && File.extname(destination).downcase != ".svg"
      unless destination.end_with?("-screenshot.png")
        error(source, line_number, "local images must be SVG or named UI screenshots")
        return
      end
    end
    @pending_anchors ||= []
    @pending_anchors << [source, line_number, destination, URI::DEFAULT_PARSER.unescape(fragment)] if fragment && !fragment.empty?
  end

  def validate_png(path)
    error(path, 1, "invalid PNG screenshot") unless valid_png?(path)
  end

  def valid_png?(path)
    content = File.binread(path)
    return false unless content.start_with?("\x89PNG\r\n\x1A\n".b)
    return false unless content.byteslice(12, 4) == "IHDR"

    dimensions = content.byteslice(16, 8)
    return false unless dimensions

    dimensions.unpack("N2").all?(&:positive?)
  rescue EOFError
    false
  end

  def validate_svg(path)
    document = REXML::Document.new(File.read(path))
    root = document.root
    unless root&.name == "svg"
      error(path, 1, "invalid SVG root")
      return
    end
    if root.attributes["width"].to_s.empty? || root.attributes["height"].to_s.empty?
      error(path, 1, "missing width or height")
    end
    error(path, 1, "missing viewBox") if root.attributes["viewBox"].to_s.empty?
    error(path, 1, "role must be img") unless root.attributes["role"] == "img"

    titles = root.elements.to_a("title")
    descriptions = root.elements.to_a("desc")
    if titles.length != 1 || descriptions.length != 1 || titles[0]&.attributes["id"].to_s.empty? || descriptions[0]&.attributes["id"].to_s.empty?
      error(path, 1, "missing accessible title or description")
    else
      if titles[0].text.to_s.strip.empty? || descriptions[0].text.to_s.strip.empty?
        error(path, 1, "accessible title and description must not be blank")
      end
      references = root.attributes["aria-labelledby"].to_s.split
      expected = [titles[0].attributes["id"], descriptions[0].attributes["id"]]
      unless (expected - references).empty?
        error(path, 1, "aria-labelledby must reference title and description")
      end
    end

    root.each_element("//*") do |element|
      name = element.name.downcase
      if %w[script iframe object embed link foreignobject].include?(name)
        error(path, 1, "script or active content is not allowed")
      end
      element.attributes.each do |attribute_name, value|
        error(path, 1, "event handlers are not allowed") if attribute_name.match?(/\Aon/i)
        next unless %w[image use feimage].include?(name)
        next unless attribute_name.match?(/(?:\A|:)(?:href|src)\z/i)
        error(path, 1, "external embedded resources are not allowed") unless value.empty? || value.start_with?("#")
      end
    end
    root.each_element("//style") do |style|
      next unless style.text.to_s.match?(/@import|javascript:|url\(\s*["']?(?:https?:|\/\/)/i)
      error(path, 1, "external embedded resources are not allowed")
    end

    styles = root.elements.to_a("//style").map { |style| style.text.to_s }.join
    unless styles.match?(/@media\s*\(\s*prefers-color-scheme\s*:\s*dark\s*\)/) || theme_pair?(path)
      error(path, 1, "missing dark-mode handling")
    end
  rescue REXML::ParseException
    error(path, 1, "invalid XML")
  end

  def theme_pair?(path)
    basename = File.basename(path)
    match = basename.match(/-(light|dark)\.svg\z/)
    return false unless match
    counterpart = match[1] == "light" ? "dark" : "light"
    File.file?(File.join(File.dirname(path), basename.sub(/-(light|dark)\.svg\z/, "-#{counterpart}.svg")))
  end

  def validate_anchors
    (@pending_anchors || []).each do |source, line_number, destination, fragment|
      next unless destination.end_with?(".md")
      anchors = @headings[destination]
      next if anchors&.include?(fragment)
      error(source, line_number, "missing heading anchor")
    end
  end
end

validator = DocumentationValidator.new(ENV.fetch("DOCS_ROOT", File.expand_path("..", __dir__))).validate
validator.report
exit(validator.success? ? 0 : 1)
