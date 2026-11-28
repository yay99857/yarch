#!/usr/bin/env bash
# GTK cursor and fonts. Theme, light/dark and icons come from the active yarch theme.
g="gsettings set org.gnome.desktop.interface"
$g cursor-theme 'Bibata-Modern-Classic'
$g cursor-size 22
$g font-name 'Inter 10'
$g monospace-font-name 'IBM Plex Mono 11'
