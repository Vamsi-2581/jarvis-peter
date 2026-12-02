# JARVIS Bridge — iOS (REAL, not fake)

iPhone app jo **HealthKit** se real data padhta hai aur Desktop Core ko push karta hai:
- 📱 iPhone battery (real)
- ⌚ Apple Watch battery + HR (real, via HealthKit)
- 📡 Har 15s desktop Core → `/device/heartbeat`
- 🔗 Mesh mein REAL node dikhayega (fake nahi)

## Build options (tu choose kar)

### A) AltStore (FREE, no $99) — iPhone pe sideload
1. Mac/Windows par [AltStore](https://altstore.io) install kar
2. Xcode mein open kar → Generic iOS Device select → Product → Archive nahi, balki **AltServer** se "Sideload" (AltStore app se)
3. Phone mein JARVIS Bridge icon aayega (7 din valid, fir re-sign)

### B) Mac + Xcode (free Apple ID signing)
1. Xcode open → this folder
2. Signing: apna Apple ID (free)
3. Run on iPhone (USB)

## Setup in app
- App open kar → CORE URL daal: `https://YOUR-CORE-URL`
  (apne Cloudflare/ngrok tunnel ka URL)
- HealthKit permission allow kar
- App background mein bhi chalayega (Background Modes on)

## Honest limits
- iOS simulator mein HealthKit **nahi** chalta → real iPhone chahiye
- Watch battery tabhi aayega jab iPhone + Watch paired ho aur HealthKit me sync ho
- Main (JARVIS/Hermes) isko compile nahi kar sakta (no Mac) — tuze 1 build step padega

## Files
- `JarvisBridgeApp.swift` — entry
- `ContentView.swift` — UI
- `JarvisCore.swift` — Core API (register/heartbeat)
- `HealthBridge.swift` — HealthKit reads
- `Info.plist` — permissions
