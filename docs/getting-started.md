# Getting started

## First capture

Press **PrintScreen** or run:

```bash
waysnip region
```

## The region selector

The screen freezes and you get a crosshair cursor with a magnifier.

- Click and drag to draw a selection box
- Drag the edges or corners to adjust
- The magnifier shows a zoomed view around the cursor for pixel-precise selection
- Press **Enter** to confirm, **Escape** to cancel

## The editor

After confirming the region, the editor opens with your screenshot.

- The toolbar at the top has all annotation tools (rectangle, arrow, text, blur, etc.)
- Pick a tool and draw on the image
- Use the color buttons and width controls to style your annotations: either color button opens one dialog for both pen and fill, with quick colors (transparent first)
- **Ctrl+Z** to undo, **Ctrl+Y** to redo, or the Undo and Redo buttons after Crop in the toolbar
- **Ctrl+G** opens the gallery
- **Ctrl+S** to save, **Ctrl+C** to copy to clipboard
- Right-click a selected annotation for a context menu (reorder layers, delete, clone)

Each tool remembers its own drawing settings. Change the pen color for arrows (with the arrow tool, or on a selected arrow) and it stays that way next time you use arrows, without affecting other tools.

Annotations are saved inside the PNG file. When you open the image later, you can still move and edit every annotation.

## Gallery

Open the gallery to browse saved screenshots:

```bash
waysnip gallery
```

- Double-click any screenshot to re-open it in the editor
- Right-click for actions: copy, edit, reveal in file manager, flatten, delete
- The gallery updates live when new screenshots are saved
