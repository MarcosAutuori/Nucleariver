# Nucleariver — Version 01

<img src="nucleariver.png" alt="Nucleariver icon" width="128">

Nucleariver is a minimalist fullscreen image viewer for very large images, created for the [Nuclide Valley](https://github.com/MarcosAutuori/nuclide-valley) educational project.

Its original purpose is to explore a high-resolution topographic chart of nuclides during classroom presentations. Large images (such as the 30,720 × 13,850 pixel rendering of Nuclide Valley) can be navigated without the menus, accidental image changes, automatic recentering and zoom resets that can interrupt a lesson. It is also useful for other detailed maps, diagrams, photographs and scientific illustrations.

## Controls

| Input | Action |
|---|---|
| Left mouse button + drag | Pan horizontally or vertically |
| Middle mouse button + drag right | Zoom in |
| Middle mouse button + drag left | Zoom out |
| Escape | Close the viewer |
| Single clicks, right button and mouse wheel | No image modification |

The image initially fits the screen. Further navigation is manual, with zoom anchored to the point where the middle-button drag begins. The original image is never modified.

## Installation (Ubuntu / Debian)

Download [Nucleariver_01.zip](Nucleariver_01.zip?raw=true), extract it and install the included Debian package:

```bash
unzip Nucleariver_01.zip
sudo apt install ./nuclide-viewer_1.1.1_all.deb
```

The public release name is Nucleariver Version 01. The Debian package and desktop launcher retain the existing internal name `nuclide-viewer` (Nuclide Viewer, package version 1.1.1) for compatibility with existing installations.

Launch from the desktop application menu (Nuclide Viewer), or use:

```bash
nuclide-viewer
nuclide-viewer /path/to/image.png
```

If no filename is provided, a file selection dialog opens.

## Implementation

- Python, Tkinter and Pillow for the interface and rendering.
- libvips to create a multi-resolution pyramid of 512-pixel image tiles on first open.
- Only the visible tiles at a suitable resolution are rendered during navigation. Tiles are cached on disk in `~/.cache/nuclide-viewer` (or the corresponding XDG cache path).
- PNG, JPEG, TIFF, WebP and other formats supported by the installed libvips loaders.
- First opening of a large image may take time and require substantial temporary and cache disk space. Later openings reuse the cache.
- Includes a custom desktop icon and corrected GNOME window class association.

The source script, desktop entry, package metadata and icon are available in this repository. The viewer does not bundle nuclear data or perform nuclear-data calculations. Two sample images are available separately in this repository.

## Sample images

Two top-view renderings of Nuclide Valley are provided in the [Sample Images](Sample%20Images/) folder for demonstration and teaching:

| Image | Resolution | Download |
|---|---:|---|
| Nuclide Valley — top view | 2048 × 923 | [nuclide_valley_top.webp](Sample%20Images/nuclide_valley_top.webp?raw=true) |
| Nuclide Valley — top view, 32K source preview | 2048 × 923 | [nuclide_valley_top_32k_preview.webp](Sample%20Images/nuclide_valley_top_32k_preview.webp?raw=true) |

Both are the WebP files supplied for publication, preserved without re-encoding. The second file is a preview identified by its original 32K filename; it is **not** the full-resolution 32K render.

![Nuclide Valley top view](Sample%20Images/nuclide_valley_top.webp)

## Português

O Nucleariver é um visualizador de imagens de alta resolução em tela cheia, desenvolvido para percorrer a carta de nuclídeos do projeto Nuclide Valley durante aulas e apresentações. Sua interface é intencionalmente mínima: arrastar com o botão esquerdo desloca a imagem; arrastar horizontalmente com o botão central controla o zoom. Os demais controles do mouse não modificam a imagem. O sistema de mosaicos permite navegar por regiões de imagens extensas sem carregar todos os pixels na interface durante cada movimento.

**Versão pública:** 01.
