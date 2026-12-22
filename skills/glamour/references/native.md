# Native screens

People judge an app against the other apps on their phone. A screen that ignores the platform reads as unfinished, whatever its taste. Start from the platform's components, then make them this product's own with the domain's colour, imagery and words.

## Android, Jetpack Compose

- `Scaffold` with a `TopAppBar`, a `NavigationBar` for three to five top places (a `NavigationRail` on tablets), and a `FloatingActionButton` when one action creates the main thing.
- `Card` or `ElevatedCard` for things with a picture, `ListItem` for settings and plain rows, `FilterChip` for filters, `ModalBottomSheet` for choices, a `Snackbar` for what just happened.
- Icons from Material Symbols as vector drawables, or `material-icons-extended`. A row's action is an `IconButton` with a content description.
- Colour from `dynamicLightColorScheme` and `dynamicDarkColorScheme` on Android 12 and later, with a fallback scheme built from one seed colour of the brand. Use the roles (`primary`, `surfaceContainer`, `onSurfaceVariant`), never raw hex in screens.
- Type from `MaterialTheme.typography` roles (`headlineSmall`, `titleMedium`, `bodyLarge`, `labelLarge`). Text in `sp`, so the system font scale applies.
- `enableEdgeToEdge()` and window insets, so content runs under the system bars without hiding behind them.
- Pictures load with a placeholder and keep their aspect ratio (posters 2 to 3, video 16 to 9). Grids use `GridCells.Adaptive`, so a tablet shows more columns instead of wider ones.
- Media players show icon controls (play, pause, skip, fullscreen), a seek bar with the time, and hide them after a few seconds.

## iOS, SwiftUI

- `NavigationStack`, a `TabView` for top places, `List` in the inset grouped style for settings, toolbar items for actions, `.sheet` for choices.
- SF Symbols for icons, Dynamic Type text styles (`.title2`, `.body`, `.caption`), the system colours with one accent.

## Flutter

- `useMaterial3: true` with `ColorScheme.fromSeed`, the Material widgets above under their Flutter names, and the Cupertino ones on iOS when the app adapts per platform.

## Looking without an emulator

An emulator is often slow or broken on the developer's machine. These draw the screen on the JVM or in a test, so a look costs seconds.

- Compose. Roborazzi renders a composable in a Robolectric test (`captureRoboImage()`), and `./gradlew recordRoborazziDebug` writes the images under `build/outputs/roborazzi/`. It can also render every `@Preview`.
- Flutter. A golden test (`matchesGoldenFile`) with `flutter test --update-goldens`.
- SwiftUI. `swift-snapshot-testing` with `assertSnapshot(of: view, as: .image)`.

With a device or simulator at hand, capture the running app instead.

```sh
adb install -r app-debug.apk && adb exec-out screencap -p > /tmp/home.png
xcrun simctl io booted screenshot /tmp/home.png
```

Shoot each screen in its states (empty, loading, error, long text), in dark and light, at font scale 2.0 and at tablet width. Read every image, then run `excalibur seen SHOT...`. Keep the images out of git, in `build/` or outside the project.
