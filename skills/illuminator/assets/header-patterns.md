# Adaptable header markup

Replace placeholder values with verified project values. Remove optional elements when assets or destinations do not exist. These snippets are templates, not finished README content.

## App icon

```html
<p align="center">
  <img src="{{relative-icon-path}}" width="96" height="96" alt="{{Product}} app icon" />
</p>

<h1 align="center">{{Product}}</h1>

<p align="center">
  <strong>{{Short product promise}}</strong><br />
  {{One factual sentence about what the product does.}}
</p>

<p align="center">
  <a href="{{primary-action-url}}"><strong>{{Download or Get started}}</strong></a>
  · <a href="{{documentation-url}}">Documentation</a>
  · <a href="CONTRIBUTING.md">Contributing</a>
</p>
```

## Theme-aware wordmark

Use this in place of the icon and title block. If there is no official website, omit the surrounding anchor.

```html
<p align="center">
  <a href="{{official-website-url}}">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="{{relative-dark-logo-path}}" />
      <img src="{{relative-light-logo-path}}" width="270" alt="{{Product}} logo" />
    </picture>
  </a>
</p>
```

## Optional screenshot

Place after the header, with a blank line separating it from HTML. Use a genuine product image and a meaningful description. If constrained image width is needed, use a simple `img` element instead.

```markdown
![{{Product}} showing {{the main user workflow}}]({{relative-screenshot-path}})
```

Continue with ordinary Markdown purpose, installation, usage, and project-specific sections. Do not center the full document.
