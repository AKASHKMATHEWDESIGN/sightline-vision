# kotlinx.serialization
-keepattributes *Annotation*, InnerClasses
-keepclassmembers class com.sightline.terminal.data.remote.** { *** Companion; kotlinx.serialization.KSerializer serializer(...); }
-keep,includedescriptorclasses class com.sightline.terminal.**$$serializer { *; }
# Retrofit
-keepattributes Signature, Exceptions
-keep,allowobfuscation interface com.sightline.terminal.data.remote.IntelApi
# WebView JS bridge
-keepclassmembers class com.sightline.terminal.ui.terminal.ChartBridge { @android.webkit.JavascriptInterface <methods>; }
