//! Generates interactive landing-page copy from `index.html` and stages the upstream book template.

use std::env;
use std::fmt::Write as _;
use std::fs;
use std::path::Path;
use std::path::PathBuf;
use std::process::Command;
use std::process::ExitCode;

struct ProjectField {
    marker: &'static str,
    tag: &'static str,
    constant: &'static str,
    documentation: &'static str,
}

const PROJECT_FIELDS: [ProjectField; 3] = [
    ProjectField {
        marker: "name",
        tag: "p",
        constant: "PROJECT_NAME",
        documentation: "Project name read from the initial HTML document.",
    },
    ProjectField {
        marker: "tagline",
        tag: "h1",
        constant: "PROJECT_TAGLINE",
        documentation: "Primary project positioning read from the initial HTML document.",
    },
    ProjectField {
        marker: "introduction",
        tag: "p",
        constant: "PROJECT_INTRODUCTION",
        documentation: "Project introduction read from the initial HTML document.",
    },
];

fn main() -> ExitCode {
    println!("cargo:rerun-if-changed=index.html");
    println!("cargo:rerun-if-changed=rings-upstream.json");
    println!("cargo:rerun-if-env-changed=RINGS_UPSTREAM_DIR");
    match generate_build_outputs() {
        Ok(()) => ExitCode::SUCCESS,
        Err(error) => {
            eprintln!("build script failed: {error}");
            ExitCode::FAILURE
        }
    }
}

fn generate_build_outputs() -> Result<(), String> {
    let manifest_dir = env::var_os("CARGO_MANIFEST_DIR")
        .map(PathBuf::from)
        .ok_or_else(|| "CARGO_MANIFEST_DIR is unavailable".to_owned())?;
    let output_dir = env::var_os("OUT_DIR")
        .map(PathBuf::from)
        .ok_or_else(|| "OUT_DIR is unavailable".to_owned())?;

    generate_project_content(&manifest_dir, &output_dir)?;
    stage_upstream_book_template(&manifest_dir, &output_dir)
}

fn stage_upstream_book_template(manifest_dir: &Path, output_dir: &Path) -> Result<(), String> {
    let upstream_root = resolve_upstream_root(manifest_dir)?;
    let template_source = upstream_root.join("docs").join("theme").join("index.hbs");
    let contents = fs::read_to_string(&template_source).map_err(|error| {
        format!(
            "cannot read upstream book template {}: {error}",
            template_source.display()
        )
    })?;
    let staged_path = output_dir.join("upstream_book_index.hbs");
    fs::write(&staged_path, contents)
        .map_err(|error| format!("cannot write {}: {error}", staged_path.display()))
}

fn resolve_upstream_root(manifest_dir: &Path) -> Result<PathBuf, String> {
    if let Some(override_dir) = env::var_os("RINGS_UPSTREAM_DIR") {
        let path = PathBuf::from(override_dir);
        if !path.as_os_str().is_empty() {
            return Ok(path);
        }
    }
    let script = manifest_dir
        .join("scripts")
        .join("ensure_upstream_rings.py");
    let output = Command::new("python3")
        .arg(&script)
        .current_dir(manifest_dir)
        .output()
        .map_err(|error| format!("cannot execute {}: {error}", script.display()))?;
    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(format!(
            "{} exited with {}: {}",
            script.display(),
            output.status,
            stderr.trim()
        ));
    }
    let resolved = String::from_utf8(output.stdout)
        .map_err(|error| format!("invalid UTF-8 path from {}: {error}", script.display()))?;
    Ok(PathBuf::from(resolved.trim()))
}

fn generate_project_content(manifest_dir: &Path, output_dir: &Path) -> Result<(), String> {
    let index_path = manifest_dir.join("index.html");
    let document = fs::read_to_string(&index_path)
        .map_err(|error| format!("cannot read {}: {error}", index_path.display()))?;
    let mut generated = String::from("// Generated from index.html; do not edit.\n\n");

    for field in &PROJECT_FIELDS {
        let value = extract_field(&document, field)?;
        writeln!(
            generated,
            "/// {}\npub(crate) const {}: &str = {value:?};\n",
            field.documentation, field.constant
        )
        .map_err(|error| format!("cannot format generated project content: {error}"))?;
    }

    let output_path = output_dir.join("project_content.rs");
    fs::write(&output_path, generated)
        .map_err(|error| format!("cannot write {}: {error}", output_path.display()))
}

fn extract_field(document: &str, field: &ProjectField) -> Result<String, String> {
    let marker = format!(r#"data-project-content="{}""#, field.marker);
    let mut matches = document.match_indices(&marker);
    let (marker_offset, _) = matches
        .next()
        .ok_or_else(|| format!("index.html lacks project-content marker {}", field.marker))?;
    if matches.next().is_some() {
        return Err(format!(
            "index.html contains duplicate project-content marker {}",
            field.marker
        ));
    }

    let prefix = document
        .get(..marker_offset)
        .ok_or_else(|| format!("invalid marker offset for {}", field.marker))?;
    let opening_offset = prefix
        .rfind('<')
        .ok_or_else(|| format!("marker {} is outside an HTML element", field.marker))?;
    let opening = document
        .get(opening_offset..marker_offset)
        .ok_or_else(|| format!("invalid opening element for {}", field.marker))?;
    if !opening.starts_with(&format!("<{} ", field.tag)) {
        return Err(format!(
            "project-content marker {} must be on a {} element",
            field.marker, field.tag
        ));
    }

    let after_marker_offset = marker_offset
        .checked_add(marker.len())
        .ok_or_else(|| format!("marker offset overflow for {}", field.marker))?;
    let after_marker = document
        .get(after_marker_offset..)
        .ok_or_else(|| format!("invalid marker boundary for {}", field.marker))?;
    let opening_end = after_marker
        .find('>')
        .ok_or_else(|| format!("unterminated opening element for {}", field.marker))?;
    let content_offset = after_marker_offset
        .checked_add(opening_end + 1)
        .ok_or_else(|| format!("content offset overflow for {}", field.marker))?;
    let remainder = document
        .get(content_offset..)
        .ok_or_else(|| format!("invalid content boundary for {}", field.marker))?;
    let closing = format!("</{}>", field.tag);
    let closing_offset = remainder
        .find(&closing)
        .ok_or_else(|| format!("missing closing element for {}", field.marker))?;
    let content = remainder
        .get(..closing_offset)
        .ok_or_else(|| format!("invalid content range for {}", field.marker))?
        .trim();
    if content.is_empty() || content.contains('<') || content.contains('&') {
        return Err(format!(
            "project-content marker {} must contain plain, non-empty text",
            field.marker
        ));
    }
    Ok(content.to_owned())
}
