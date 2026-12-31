# Before Launch, for Sublime Text

Names what a visitor, a chat app or a search engine would trip over in your pages, each with its line. It only reads and changes nothing.

![A page with its findings under it: a default title, noindex, an address on the own computer, a link to a file that isn't there](https://raw.githubusercontent.com/LaunchYay/sublime-before-launch/main/docs/screenshot.png)

Open the command palette and type `Before Launch`:

- **Check This Page** reads the HTML file in front of you, saved or not.
- **Check a Folder of Pages** reads every `.html` file in a folder, such as `dist`, `public` or `_site`. Links that begin with `/` count from that folder.
- **Check an Address** opens a page that runs, on your own computer or online, and also measures its share picture, reads robots.txt and opens up to 25 of its own links.

<kbd>F4</kbd> and a double click take you from a finding to its place. `MEND` hurts a launch, `look` needs your judgment.

## What it names

- a title that is missing or still `Vite App`, no description, no `og:image` or one that isn't a whole address, no viewport
- `noindex` that was meant for the test site
- addresses that work on your own computer only, and those of a preview site
- links and pictures whose file isn't there
- lorem ipsum, `TODO`, `Your company here`
- links that lead nowhere, pictures without `alt`, no `lang`, no `h1` or several

A layout or a partial has no `<head>` of its own, so it isn't asked for one. What a template fills in, such as `{{ url }}`, is left alone. Words inside a script or an SVG are skipped.

## What it doesn't do

It doesn't check whether your HTML is valid, and it doesn't run scripts: a page that a script draws looks empty to it, as it does to many readers. The first two commands send nothing over the network.

## Install

In [Package Control](https://packagecontrol.io/installation), choose **Install Package** and then **Before Launch**. Or put this folder in your `Packages` folder under the name `Before Launch`. It needs Sublime Text 4.

It adds no key bindings and no context menu. If you want a key, put this in your own keymap:

```json
{ "keys": ["ctrl+alt+l"], "command": "before_launch_page" }
```

## Tests

`tests/` puts one mistake of each kind in a page and checks that each is named at its place, that a good page has nothing, and that the three commands work in Sublime Text itself, on Linux and Windows. macOS was not tried.

## Who makes it

[LaunchYay](https://launchyay.com), where founders launch together every Tuesday. An AI agent helped to write it. The same check without an editor stands at [launchyay.com/check](https://launchyay.com/check). MIT license.
