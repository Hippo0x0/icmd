Pod::Spec.new do |spec|
  spec.name         = 'ICMDKit'
  spec.version      = '2.0.0'
  spec.summary      = 'Turn any live iOS app into a scriptable localhost service for humans & AI agents (DEBUG-only, Swift & ObjC).'
  spec.description  = <<-DESC
    ICMDKit (part of icmd) is a DEBUG-only, loopback-only JSON-RPC server for
    inspecting and driving a live UIKit app during local development and AI-agent
    workflows. Provides view-tree inspection, screenshots, tap/scroll/autoScroll,
    text entry, UIAlertController/modal dismissal, and app-defined commands.
  DESC
  spec.homepage     = 'https://github.com/Hippo0x0/icmd'
  spec.license      = { :type => 'MIT', :file => 'LICENSE' }
  spec.author       = { 'Copytain' => 'hippo0x0@gmail.com' }
  spec.source       = { :git => 'https://github.com/Hippo0x0/icmd.git', :tag => spec.version.to_s }

  spec.platform         = :ios, '13.0'
  spec.swift_versions   = ['5.7', '5.8', '5.9', '6.0']
  spec.default_subspecs = 'Swift'

  spec.subspec 'Swift' do |swift|
    swift.source_files = 'Sources/iDebugCommandKit/**/*.swift'
    swift.frameworks   = 'Foundation', 'UIKit'
    swift.pod_target_xcconfig = {
      'SWIFT_ACTIVE_COMPILATION_CONDITIONS[config=Debug]' => '$(inherited) I_DEBUG_COMMAND_KIT'
    }
  end

  spec.subspec 'ObjC' do |objc|
    objc.source_files        = 'Sources/iDebugCommandKitObjC/**/*.{h,m}'
    objc.public_header_files = 'Sources/iDebugCommandKitObjC/include/**/*.h'
    objc.frameworks          = 'Foundation', 'UIKit', 'QuartzCore'
    objc.pod_target_xcconfig = {
      'GCC_PREPROCESSOR_DEFINITIONS[config=Debug]' => '$(inherited) I_DEBUG_COMMAND_KIT=1'
    }
  end
end
