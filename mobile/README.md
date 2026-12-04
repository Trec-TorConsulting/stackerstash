# Stackers Stash Mobile (iOS & Android)

Native companion and full collection client for **Stackers Stash**, built with **Expo SDK 58** and **React Native**.

---

## Features

- **Native Scan Capture (Expo CameraView):**
  - Full-bleed preview with **soft corner-bracket** framing (no dashed lock ring / no live CV on the capture session).
  - Manual shutter Front→Back flow, torch, zoom presets, and photo-library import.
  - Scan tab / Scan Next always resets to a fresh Capture screen.
  - Identify + category editing happen on **Scan Review** (not during preview).
  - Assist/CV helpers live under `src/scan/assist/` for a future Vision Camera path and are not imported by Capture.
  - Tactile native haptic feedback (`expo-haptics`).
- **AI Smart Attribution & Intake Staging:**
  - Fast client-side review before vault ingestion (identify never auto-creates vault items).
  - Multi-image multipart upload to `/catalog/items/<id>/photos`.
  - Machine vision recognition integration via `/vision/identify` (taxonomy path + field confidences).
- **API-First Integration:**
  - Direct communication with the Django REST API backend (`/auth/...`, `/catalog/...`, `/analytics/...`, `/valuation/...`).
  - Hardware-backed session persistence via iOS Keychain / Android Keystore (`expo-secure-store`).
  - Seamless multi-workspace / vault switching with automatic `X-Workspace-Id` header injection.
- **Full Vault & Portfolio Dashboard:**
  - Real-time search and category filtering (Coins, Bullion, Currency, Cards).
  - Item detail inspection with high-resolution photo galleries and specifications.
  - Total vault valuation, gain/loss metrics, asset allocation breakdowns, and live Gold/Silver/Platinum/Palladium spot prices.

---

## Local Development & iPhone Testing ($0 Cost with Free Apple ID)

You do **not** need a paid \$99/year Apple Developer account to run and test this app on your physical iPhone.

### Step 1: Open the Native iOS Workspace in Xcode
1. Open the project in Xcode:
   ```bash
   open mobile/ios/StackersStash.xcworkspace
   ```
2. In Xcode, navigate to **Xcode $\rightarrow$ Settings $\rightarrow$ Accounts** and add your free personal Apple ID.

### Step 2: Configure Code Signing
1. In Xcode's project navigator, select the top-level **StackersStash** project.
2. Under the **Signing & Capabilities** tab:
   - Check **Automatically manage signing**.
   - Under **Team**, select your **Personal Team** (`Your Name (Personal Team)`).
   - Bundle Identifier defaults to `com.stackerstash.mobile` (or append a unique suffix if prompted by Xcode).

### Step 3: Run on Physical iPhone (Over Wi-Fi or USB)
1. Plug your iPhone into your Mac via USB and tap **Trust This Computer**.
2. In Xcode, open **Window $\rightarrow$ Devices and Simulators** (`Cmd + Shift + 2`).
3. Select your iPhone in the left sidebar and check **Connect via network**. You can now unplug the cable!
4. Ensure **Developer Mode** is turned on on your iPhone (**Settings $\rightarrow$ Privacy & Security $\rightarrow$ Developer Mode**).
5. In Xcode's top toolbar, select your iPhone as the target device and click **Run** (or `Cmd + R`).
6. Alternatively, from the terminal:
   ```bash
   cd mobile
   npx expo run:ios --device
   ```

*Note: Free Apple ID provisioning profiles last 7 days. Rebuilding or launching from Xcode refreshes the profile automatically.*

---

## Connecting to Your Backend Server

When running on your iPhone, `localhost:8000` refers to the phone itself. To connect to your local development backend:
1. Ensure your Mac and iPhone are on the same local Wi-Fi network.
2. Find your Mac's local IP address (`ipconfig getifaddr en0` or via System Settings $\rightarrow$ Wi-Fi $\rightarrow$ Details).
3. On the login screen or in **Settings $\rightarrow$ Backend Server**, configure the endpoint:
   ```text
   http://192.168.1.xxx:8000
   ```
4. For production, point to:
   ```text
   https://stackerstash.com
   ```
   (The app appends `/api/v1`; `https://` is required for non-local hosts.)

---

## Capture vs assist helpers

Expo Camera SDK 58 does **not** expose a continuous preview frame-processor API. **Capture** (`CaptureScreen`) is preview + shutter only.

- Assist prototypes live under `mobile/src/scan/assist/` and are **not** wired into Capture (competing `takePictureAsync` loops hurt shutter latency).
- **Native Vision / Vision Camera:** preferred long-term path for soft-assist / lock; rebuild the custom dev client if you add one — Expo Go will not pick up new native code:

```bash
cd mobile
npx expo run:ios --device
# or open mobile/ios/*.xcworkspace and Run from Xcode
```

---

## Running Automated Tests

To run the Jest test suite across secure storage, API integration, auth flows, camera scanning, and vault views:
```bash
cd mobile
npm test
```
To run TypeScript type checks and the Jest coverage gate (`coverageThreshold` is enforced in `package.json`):
```bash
cd mobile
npx tsc --noEmit
npm run test:coverage
```


## In-app purchases (StoreKit / Play Billing)

Mobile Settings **Upgrade** / **Restore** use `expo-iap` against these monthly SKUs (must match App Store Connect / Play Console and Django `_IAP_PRODUCT_TO_TIER`):

- `com.stackerstash.plus.monthly`
- `com.stackerstash.unlimited.monthly`
- `com.stackerstash.dealer_pro.monthly`
- `com.stackerstash.dedicated.monthly`

After purchase/restore, the app calls `POST /api/v1/billing/iap/verify`. If products are missing, Upgrade fails closed with a clear message (no local fake tier). Rebuild the native app after adding the `expo-iap` plugin (`npx expo run:ios --device`).
