use std::fmt::Write as _;

/// Initial string capacity reserved when appending generated theme CSS.
pub(super) const THEME_CSS_CAPACITY: usize = 32_000;

/// Classical serif font stack aligned with the Pacioli-derived Rings geometric mark.
pub(super) const SERIF_FONT: &str = "'Iowan Old Style', 'Palatino Linotype', Palatino, 'Book Antiqua', Baskerville, 'Source Han Serif SC', 'Noto Serif CJK SC', 'Songti SC', Georgia, serif";

/// Monospace font stack reserved strictly for code samples, cryptographic identifiers, and numeric badges.
pub(super) const MONO_FONT: &str =
    "ui-monospace, 'SF Mono', 'SFMono-Regular', Menlo, Consolas, 'Liberation Mono', monospace";

/// Console page theme rules.
mod console;
/// Dialog and modal theme rules.
mod dialogs;
/// Site footer theme rules.
mod footer;
/// Guide and documentation theme rules.
mod guide;
/// Landing page theme rules.
mod landing;
/// Navigation bar theme rules.
mod navigation;
/// Responsive layout override theme rules.
mod responsive;
/// Topology view theme rules.
mod topology;

/// Color palette tokens shared across generated theme stylesheet sections.
#[derive(Clone, Copy)]
struct Theme {
    /// Primary page background color.
    page: &'static str,
    /// Alternate page background color.
    page_alt: &'static str,
    /// Primary panel surface color.
    panel: &'static str,
    /// Alternate panel surface color.
    panel_alt: &'static str,
    /// Standard divider and border color.
    line: &'static str,
    /// Emphasized border color.
    line_strong: &'static str,
    /// Primary foreground text color.
    ink: &'static str,
    /// Secondary foreground text color.
    ink_soft: &'static str,
    /// Muted caption and helper text color.
    muted: &'static str,
    /// Primary accent color.
    accent: &'static str,
    /// Teal semantic highlight color.
    teal: &'static str,
    /// Amber semantic highlight color.
    amber: &'static str,
}

/// Default warm paper palette. Ink, accent, and teal derive from the logo
/// (`assets/icons/rings.svg`: #605755 / #bc593f / #0081a1); accent and teal are darkened
/// until text contrast on `page` is at least 4.5:1, and surfaces are limited to two
/// page tones plus two panel tones so cards separate without stacked creams.
const WARM: Theme = Theme {
    page: "#f5efe4",
    page_alt: "#faf6ee",
    panel: "#fdfbf7",
    panel_alt: "#f8f3ea",
    line: "#e5ddcf",
    line_strong: "#d8cdbb",
    ink: "#231f1e",
    ink_soft: "#3d3634",
    muted: "#73665c",
    accent: "#a64b32",
    teal: "#006f8b",
    amber: "#8a5a12",
};

/// Appends all generated theme stylesheet rules to `css`.
pub(super) fn append(css: &mut String) {
    navigation::append(css, WARM);
    landing::append(css, WARM);
    guide::append(css, WARM);
    footer::append(css, WARM);
    console::append(css, WARM);
    topology::append(css, WARM);
    dialogs::append(css, WARM);
    responsive::append(css);
}

/// Appends themed header navigation rules under `scope`: plain text links rather than
/// bordered buttons. The current page is marked by ink color and an accent underline;
/// hover only shifts the text color, so the header carries no boxed chrome.
fn themed_nav(css: &mut String, scope: &str, theme: Theme) {
    rule(
        css,
        &format!("{scope} .header-nav-button,{scope} .header-external-link"),
        &[
            ("min-height", "34px"),
            ("border", "0"),
            ("border-radius", "0"),
            ("background", "transparent"),
            ("color", theme.muted),
            ("box-shadow", "none"),
        ],
    );
    rule(
        css,
        &format!("{scope} .header-nav-button:hover,{scope} .header-external-link:hover"),
        &[
            ("background", "transparent"),
            ("color", theme.accent),
        ],
    );
    rule(
        css,
        &format!("{scope} .header-nav-button.active"),
        &[
            ("background", "transparent"),
            ("color", theme.ink),
            ("text-decoration", "underline"),
            ("text-decoration-color", theme.accent),
            ("text-decoration-thickness", "2px"),
            ("text-underline-offset", "7px"),
        ],
    );
}

/// Returns a `1px solid` CSS border shorthand for a known theme line color.
fn border(color: &'static str) -> &'static str {
    match color {
        "#e5ddcf" => "1px solid #e5ddcf",
        "#d8cdbb" => "1px solid #d8cdbb",
        _ => "1px solid currentColor",
    }
}

/// Appends a single CSS rule block for `selector` and its property `declarations`.
fn rule(css: &mut String, selector: &str, declarations: &[(&str, &str)]) {
    css.push('\n');
    css.push_str(selector);
    css.push('{');
    for (name, value) in declarations {
        let _ = write!(css, "{name}:{value};");
    }
    css.push('}');
}

/// Appends a CSS `@media` block containing the given selector rules.
fn media(css: &mut String, query: &str, rules: &[(&str, &[(&'static str, &'static str)])]) {
    let _ = write!(css, "\n@media {query}{{");
    for (selector, declarations) in rules {
        rule(css, selector, declarations);
    }
    css.push('}');
}
