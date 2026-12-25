# Pure Native Android APK Guide (Capacitor — 0% Chrome UI)

Your live **NEURON AI** backend is already configured with `capacitor.config.json`.
If you ever want a 100% pure Android WebView APK (zero Chrome loading line ever), run these commands on your laptop with **Node.js + Android Studio** installed:

```bash
npm init -y
npm install @capacitor/core @capacitor/cli @capacitor/android
npx cap add android
npx cap sync android
npx cap open android
```

Then in Android Studio: **Build → Build Bundle(s) / APK(s) → Build APK(s)**.
Because `server.url` points to `https://neuron-ai-5c2w.onrender.com`, all future GitHub → Render updates still appear live without rebuilding the APK!
