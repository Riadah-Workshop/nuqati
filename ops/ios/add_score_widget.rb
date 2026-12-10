#!/usr/bin/env ruby
# Adds the Nuqati score widget (driver_app/ios_score_widget) to the generated Xcode project of the driver app.
#
#   ruby ops/ios/add_score_widget.rb <driver_app/ios> <driver_app/ios_score_widget>
#
# Run after ops/ios/prepare_ios_project.py (it reads the bundle id that script set). It:
#   * copies the widget's files into ios/NuqatiScoreWidget and makes the app-extension target "NuqatiScoreWidget"
#     (bundle id "<app id>.ScoreWidget", iOS 17, version and build number from Flutter's Generated.xcconfig);
#   * gives the app and the widget the same App Group, "group.<app id>" (the app writes the score there, the widget reads it);
#   * embeds the widget in the app, before Flutter's "Thin Binary" script (after it, Xcode reports a build cycle).
# A second run changes nothing. Uses the xcodeproj gem, which CocoaPods installs.
require 'fileutils'

begin
  require 'xcodeproj'
rescue LoadError
  # CocoaPods from Homebrew keeps its gems to itself.
  system('gem', 'install', '--user-install', '--no-document', 'xcodeproj') or abort('could not install the xcodeproj gem')
  Gem.clear_paths
  require 'xcodeproj'
end

NAME = 'NuqatiScoreWidget'
SUFFIX = '.ScoreWidget'
DEPLOYMENT_TARGET = '17.0'
FILES = %w[NuqatiScoreWidget.swift Info.plist Widget.xcconfig PrivacyInfo.xcprivacy].freeze
GROUPS_KEY = 'com.apple.security.application-groups'

ios_dir, source_dir = ARGV
abort('usage: add_score_widget.rb <ios dir> <widget source dir>') unless ios_dir && source_dir
project_path = File.join(ios_dir, 'Runner.xcodeproj')
project = Xcodeproj::Project.open(project_path)
runner = project.targets.find { |t| t.name == 'Runner' } or abort('the project has no Runner target')
if project.targets.any? { |t| t.name == NAME }
  puts "#{NAME} is already in the project"
  exit 0
end

app_id = runner.build_configurations.map { |c| c.build_settings['PRODUCT_BUNDLE_IDENTIFIER'] }.compact.uniq
abort("the Runner target has no single bundle id: #{app_id.inspect}") unless app_id.size == 1 && app_id.first !~ /\$/
app_id = app_id.first
group_id = "group.#{app_id}"

# ---- files -----------------------------------------------------------------------------------------------------------------
widget_dir = File.join(ios_dir, NAME)
FileUtils.mkdir_p(widget_dir)
FILES.each do |name|
  source = File.join(source_dir, name)
  abort("#{source} is missing") unless File.size?(source)
  FileUtils.cp(source, File.join(widget_dir, name))
end
entitlements = { GROUPS_KEY => [group_id] }
Xcodeproj::Plist.write_to_path(entitlements, File.join(widget_dir, "#{NAME}.entitlements"))

# The app: the same group, added to the entitlements prepare_ios_project.py wrote (push notifications stay as they are).
runner_entitlements = File.join(ios_dir, 'Runner', 'Runner.entitlements')
abort("#{runner_entitlements} is missing: run prepare_ios_project.py first") unless File.size?(runner_entitlements)
existing = Xcodeproj::Plist.read_from_path(runner_entitlements)
existing[GROUPS_KEY] = ((existing[GROUPS_KEY] || []) + [group_id]).uniq
Xcodeproj::Plist.write_to_path(existing, runner_entitlements)

# ---- target ----------------------------------------------------------------------------------------------------------------
target = project.new_target(:app_extension, NAME, :ios, DEPLOYMENT_TARGET, nil, :swift)
group = project.main_group.new_group(NAME, NAME)
swift = group.new_file('NuqatiScoreWidget.swift')
group.new_file('Info.plist')
group.new_file("#{NAME}.entitlements")
xcconfig = group.new_file('Widget.xcconfig')
target.add_file_references([swift])
target.add_resources([group.new_file('PrivacyInfo.xcprivacy')])   # Apple's privacy manifest, inside the widget itself

# Every build the app has (Debug, Release, Profile) must exist for the widget too.
runner.build_configurations.each do |app_config|
  next if target.build_configurations.any? { |c| c.name == app_config.name }
  target.add_build_configuration(app_config.name, app_config.name == 'Debug' ? :debug : :release)
end
team = runner.build_configurations.map { |c| c.build_settings['DEVELOPMENT_TEAM'] }.compact.first
target.build_configurations.each do |config|
  config.base_configuration_reference = xcconfig
  settings = config.build_settings
  settings['PRODUCT_BUNDLE_IDENTIFIER'] = app_id + SUFFIX
  settings['PRODUCT_NAME'] = '$(TARGET_NAME)'
  settings['INFOPLIST_FILE'] = "#{NAME}/Info.plist"
  settings['GENERATE_INFOPLIST_FILE'] = 'NO'
  settings['CODE_SIGN_ENTITLEMENTS'] = "#{NAME}/#{NAME}.entitlements"
  settings['CODE_SIGN_STYLE'] = 'Automatic'
  settings['DEVELOPMENT_TEAM'] = team if team
  settings['IPHONEOS_DEPLOYMENT_TARGET'] = DEPLOYMENT_TARGET
  settings['TARGETED_DEVICE_FAMILY'] = '1'
  settings['SWIFT_VERSION'] = '5.0'
  settings['SKIP_INSTALL'] = 'YES'
  settings['APPLICATION_EXTENSION_API_ONLY'] = 'YES'
  settings['LD_RUNPATH_SEARCH_PATHS'] = ['$(inherited)', '@executable_path/Frameworks', '@executable_path/../../Frameworks']
  settings['ENABLE_BITCODE'] = 'NO'
end

# ---- embed in the app ------------------------------------------------------------------------------------------------------
runner.add_dependency(target)
embed = runner.new_copy_files_build_phase('Embed Foundation Extensions')
embed.symbol_dst_subfolder_spec = :plug_ins
embedded = embed.add_file_reference(target.product_reference, true)
embedded.settings = { 'ATTRIBUTES' => ['RemoveHeadersOnCopy'] }
thin = runner.build_phases.index { |phase| phase.respond_to?(:name) && phase.name == 'Thin Binary' }
abort('the Runner target has no "Thin Binary" phase: the Flutter template changed') unless thin
runner.build_phases.move(embed, thin)

project.save
puts "Added #{NAME} (#{app_id + SUFFIX}), App Group #{group_id}, embedded before Thin Binary"
