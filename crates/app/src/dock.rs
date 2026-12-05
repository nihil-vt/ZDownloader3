//! The JD2 bottom dock: two toggleable group boxes above the status strip — "Download
//! Overview" (the list at a glance) and "File Properties" (the selected download, JD2's
//! properties panel in a dialog's skin). Both follow the theme's light-dialog colours, as
//! Options and the Scheduler do.

use std::collections::VecDeque;
use std::time::{Duration, Instant};

use egui::{Pos2, Rect, Shape, Stroke, Ui, pos2, vec2};

use crate::model::Item;
use crate::winui::{self, LIGHT_TEXT, MUTED};

/// What the dock's buttons send back; the app applies it (a missing panel must not be drawn).
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Action {
    HideOverview,
    HideProperties,
}

/// The dock's height when shown; the panes above it lose this much.
pub const DOCK_H: f32 = 170.0;

/// How often the speed meter takes a sample, and how much history it keeps (60 seconds).
const SAMPLE_EVERY: Duration = Duration::from_millis(500);
const MAX_SAMPLES: usize = 120;

/// JD2's speed meter: a short history of total download bytes/second. The app samples it; the
/// Overview panel draws it. Kept here so the drawing and its bounded history stay together.
#[derive(Default)]
pub struct SpeedMeter {
    samples: VecDeque<f64>,
    last: Option<Instant>,
}

impl SpeedMeter {
    /// Take one sample no more than twice per second. Non-finite/negative rates read as zero.
    pub fn sample(&mut self, bytes_per_second: f64, now: Instant) {
        if self
            .last
            .is_some_and(|at| now.duration_since(at) < SAMPLE_EVERY)
        {
            return;
        }
        self.last = Some(now);
        if self.samples.len() == MAX_SAMPLES {
            self.samples.pop_front();
        }
        self.samples.push_back(if bytes_per_second.is_finite() {
            bytes_per_second.max(0.0)
        } else {
            0.0
        });
    }

    /// Paint the history in `rc`, auto-scaled to its peak. A single sample is a flat line; an
    /// empty or all-zero meter draws nothing.
    pub fn paint(&self, p: &egui::Painter, rc: Rect) {
        let rc = winui::rect(rc);
        if rc.width() < 4.0 || rc.height() < 4.0 {
            return;
        }
        let n = self.samples.len();
        if n == 0 || self.samples.iter().all(|v| *v <= 0.0) {
            return;
        }
        let grid = MUTED().gamma_multiply(0.22);
        for part in [0.25, 0.5, 0.75] {
            let y = rc.top() + rc.height() * part;
            p.line_segment(
                [pos2(rc.left(), y), pos2(rc.right(), y)],
                Stroke::new(1.0, grid),
            );
        }
        p.line_segment(
            [pos2(rc.left(), rc.bottom()), pos2(rc.right(), rc.bottom())],
            Stroke::new(1.0, MUTED().gamma_multiply(0.4)),
        );
        let peak = self.samples.iter().copied().fold(0.0, f64::max).max(1.0);
        let y_of = |v: f64| rc.bottom() - 1.0 - (v / peak) as f32 * (rc.height() - 2.0);
        if n == 1 {
            let y = y_of(self.samples[0]);
            p.line_segment(
                [pos2(rc.left(), y), pos2(rc.right(), y)],
                Stroke::new(1.25, crate::theme::colors().accent),
            );
            return;
        }
        let points: Vec<Pos2> = self
            .samples
            .iter()
            .copied()
            .enumerate()
            .map(|(i, v)| pos2(rc.left() + rc.width() * i as f32 / (n - 1) as f32, y_of(v)))
            .collect();
        let fill = crate::theme::colors().accent.gamma_multiply(0.14);
        for pair in points.windows(2) {
            p.add(Shape::convex_polygon(
                vec![
                    pos2(pair[0].x, rc.bottom()),
                    pair[0],
                    pair[1],
                    pos2(pair[1].x, rc.bottom()),
                ],
                fill,
                Stroke::NONE,
            ));
        }
        for pair in points.windows(2) {
            p.line_segment(
                [pair[0], pair[1]],
                Stroke::new(1.25, crate::theme::colors().accent),
            );
        }
    }
}

/// The list at a glance (the JD2 Overview panel's information, computed from `items`).
#[derive(Default)]
struct Overview {
    total: usize,
    complete: usize,
    failed: usize,
    stopped: usize,
    running: usize,
    bytes_total: u64,
    bytes_done: u64,
    speed: f64,
    eta: Option<String>,
}

fn overview(items: &[Item]) -> Overview {
    let mut o = Overview {
        total: items.len(),
        ..Default::default()
    };
    for i in items {
        match i.status {
            crate::model::Status::Complete => o.complete += 1,
            crate::model::Status::Error => o.failed += 1,
            _ => {
                if i.live.is_some() {
                    o.running += 1;
                } else {
                    o.stopped += 1;
                }
            }
        }
        o.bytes_total = o.bytes_total.saturating_add(i.size.unwrap_or(0));
        o.bytes_done = o.bytes_done.saturating_add(i.downloaded);
        o.speed += i.rate();
    }
    let remaining = o.bytes_total.saturating_sub(o.bytes_done);
    if o.speed > 1.0 && remaining > 0 {
        let secs = remaining as f64 / o.speed;
        o.eta = Some(eta_text(secs));
    }
    o
}

fn eta_text(secs: f64) -> String {
    if !secs.is_finite() || secs < 0.0 {
        return "?".to_owned();
    }
    let s = secs.round() as u64;
    if s < 60 {
        return format!("{s} s");
    }
    let m = s / 60;
    if m < 60 {
        return format!("{m} min {} s", s % 60);
    }
    let h = m / 60;
    format!("{h} h {} min", m % 60)
}

/// What the dock shows; none of its drawing can fail (a zero-height dock is just not called).
// The 10 arguments are the window's own, split between its two panels; allowing rather than
// wrapping them in a struct to satisfy a lint.
#[allow(clippy::too_many_arguments)]
pub fn dock(
    ui: &mut Ui,
    o: Pos2,
    w: f32,
    top: f32,
    bottom: f32,
    items: &[Item],
    speed_meter: &SpeedMeter,
    selected: Option<&Item>,
    selected_count: usize,
    show_overview: bool,
    show_properties: bool,
) -> Option<Action> {
    let p = ui.painter().clone();
    let mut action = None;
    let pad = 6.0;
    let right = o.x + w - pad;
    let left = o.x + pad;
    // Split the room between the two panels (JD2's Overview is roomier).
    let (ov_left, ov_right, prop_left) = match (show_overview, show_properties) {
        (true, true) => {
            let mid = left + (right - left) * 0.44;
            (left, mid - 3.0, mid + 3.0)
        }
        (true, false) => (left, right, 0.0),
        (false, true) => (0.0, 0.0, left),
        (false, false) => return None,
    };
    if show_overview {
        let rc = Rect::from_min_max(pos2(ov_left, top), pos2(ov_right, bottom));
        panel(
            &p,
            rc,
            crate::i18n::t("Download Overview"),
            Action::HideOverview,
            &mut action,
            ui,
        );
        let ov = overview(items);
        // The grid: two label+value columns, in English point offsets.
        let rows: [(&str, String); 10] = [
            ("Downloads", crate::i18n::integer(ov.total as u64)),
            ("Running", crate::i18n::integer(ov.running as u64)),
            ("Complete", crate::i18n::integer(ov.complete as u64)),
            ("Failed", crate::i18n::integer(ov.failed as u64)),
            ("Stopped", crate::i18n::integer(ov.stopped as u64)),
            ("Total size", crate::dialogs::dialog_size(ov.bytes_total)),
            ("Bytes loaded", crate::dialogs::dialog_size(ov.bytes_done)),
            (
                "Remaining",
                crate::dialogs::dialog_size(ov.bytes_total.saturating_sub(ov.bytes_done)),
            ),
            ("Speed", crate::model::rate(ov.speed)),
            ("ETA", ov.eta.clone().unwrap_or_else(|| "—".to_owned())),
        ];
        let summary = rows
            .iter()
            .map(|(label, value)| format!("{}: {value}", crate::i18n::t(label)))
            .collect::<Vec<_>>()
            .join(", ");
        winui::readable(
            ui,
            winui::rect(Rect::from_min_max(
                pos2(rc.left() + 6.0, rc.top() + 28.0),
                pos2(rc.right() - 6.0, rc.top() + 116.0),
            )),
            "dock-overview-values",
            &summary,
        );
        let col_w = (rc.width() - 8.0) / 2.0;
        for (i, (label, value)) in rows.iter().enumerate() {
            let col = i % 2;
            let row = i / 2;
            let x = rc.left() + 10.0 + col as f32 * col_w;
            let y = rc.top() + 34.0 + row as f32 * 21.0;
            winui::text(&p, x, y, label, MUTED());
            let wlabel = winui::text_width(&p, label) + 6.0;
            winui::text(&p, x + wlabel, y, value, LIGHT_TEXT());
        }
        // JD2's speed meter: the last minute of total download speed under the grid.
        let graph = Rect::from_min_max(
            pos2(rc.left() + 10.0, rc.top() + 130.0),
            pos2(rc.right() - 10.0, rc.bottom() - 8.0),
        );
        speed_meter.paint(&p, graph);
    }
    if show_properties {
        let rc = Rect::from_min_max(pos2(prop_left, top), pos2(right, bottom));
        panel(
            &p,
            rc,
            crate::i18n::t("File Properties"),
            Action::HideProperties,
            &mut action,
            ui,
        );
        let rows: Vec<(String, String)> = match selected {
            Some(item) => properties(item),
            None if selected_count > 1 => vec![(
                "Selected".to_owned(),
                crate::i18n::fmt(
                    crate::i18n::t("{n} downloads"),
                    &[("n", &crate::i18n::integer(selected_count as u64))],
                ),
            )],
            None => vec![("Selection".to_owned(), "—".to_owned())],
        };
        let summary = rows
            .iter()
            .map(|(label, value)| format!("{}: {value}", crate::i18n::t(label)))
            .collect::<Vec<_>>()
            .join(", ");
        winui::readable(
            ui,
            winui::rect(Rect::from_min_max(
                pos2(rc.left() + 6.0, rc.top() + 28.0),
                pos2(rc.right() - 6.0, rc.bottom() - 6.0),
            )),
            "dock-property-values",
            &summary,
        );
        let x = rc.left() + 10.0;
        let mut y = rc.top() + 34.0;
        for (label, value) in rows.into_iter().take(5) {
            winui::text(&p, x, y, &label, MUTED());
            let wlabel = winui::text_width(&p, &label) + 6.0;
            winui::fit(
                ui,
                &p,
                x + wlabel,
                y,
                &value,
                LIGHT_TEXT(),
                rc.right() - 10.0,
                ("dock-prop", label.clone()),
            );
            y += 21.0;
        }
    }
    action
}

/// The panel frame + its title inside the top line + a close button at the right.
fn panel(
    p: &egui::Painter,
    rc: Rect,
    caption: &str,
    action: Action,
    out: &mut Option<Action>,
    ui: &mut Ui,
) {
    winui::group_box(p, winui::rect(rc), None);
    let title_right = rc.right() - 28.0;
    let title = winui::ellipsize(p, &winui::tahoma_bold(), caption, (title_right - rc.left() - 10.0).max(0.0));
    winui::text_font(p, winui::tahoma_bold(), rc.left() + 10.0, rc.top() + 17.0, &title, LIGHT_TEXT());
    let panel = ui.interact(
        winui::rect(rc),
        egui::Id::unique(("dock-panel", caption)),
        egui::Sense::hover(),
    );
    winui::expose(&panel, egui::Role::Group, caption, true, None);
    let panel_ui = ui.new_child(egui::UiBuilder::new().accessibility_parent(panel.id));
    let x = rc.right() - 22.0;
    let close = panel_ui.interact(
        Rect::from_min_size(pos2(x, rc.top() + 6.0), vec2(18.0, 15.0)),
        egui::Id::unique(("dock-close", caption)),
        egui::Sense::click(),
    );
    let close_label = crate::i18n::fmt(crate::i18n::t("Close {panel}"), &[("panel", caption)]);
    winui::expose(&close, egui::Role::Button, &close_label, true, None);
    if close.clicked() {
        *out = Some(action);
    }
    let ink = if close.hovered() {
        LIGHT_TEXT()
    } else {
        MUTED()
    };
    winui::text(p, x + 5.0, rc.top() + 17.0, "×", ink);
}

fn properties(item: &Item) -> Vec<(String, String)> {
    let host = item
        .url
        .host_str()
        .map(|h| h.strip_prefix("www.").unwrap_or(h).to_owned())
        .unwrap_or_else(|| "—".to_owned());
    let size = match item.size {
        Some(s) => format!(
            "{} of {}",
            crate::dialogs::dialog_size(item.downloaded),
            crate::dialogs::dialog_size(s)
        ),
        None => crate::dialogs::dialog_size(item.downloaded),
    };
    let checksum = item
        .checksum
        .as_ref()
        .map(|h| format!("{:?} — {} bytes of digest", h.algo, h.value.len()))
        .unwrap_or_else(|| "—".to_owned());
    let package = item
        .package
        .as_ref()
        .map(|p| p.name.clone())
        .unwrap_or_else(|| "—".to_owned());
    vec![
        ("File name".to_owned(), item.file_name.clone()),
        ("From".to_owned(), host),
        (
            "Save to".to_owned(),
            item.dest.to_string_lossy().into_owned(),
        ),
        ("Size".to_owned(), size),
        ("Status".to_owned(), item.status_text()),
        ("Category".to_owned(), item.category.key().into_owned()),
        (
            "Added".to_owned(),
            item.added.clone().unwrap_or_else(|| "—".to_owned()),
        ),
        ("Checksum".to_owned(), checksum),
        ("Package".to_owned(), package),
    ]
}

// ---------------------------------------------------------------------------
// The link grabber's own dock (JD2's linkgrabber overview + package properties).

/// The link grabber's dock: applies the same two toggles (View → Download overview / File
/// properties) the downloads dock uses, showing the grabber's aggregates instead.
#[allow(clippy::too_many_arguments)]
pub fn grabber_dock(
    ui: &mut Ui,
    o: Pos2,
    w: f32,
    top: f32,
    bottom: f32,
    summary: &crate::grabber::GrabberSummary,
    current: Option<&crate::grabber::PackageSummary>,
    show_overview: bool,
    show_properties: bool,
) -> Option<Action> {
    let p = ui.painter().clone();
    let mut action = None;
    let (ov_left, ov_right, prop_left) = match (show_overview, show_properties) {
        (true, true) => {
            let mid = o.x + (w) * 0.44 + 6.0;
            (o.x + 6.0, mid - 3.0, mid + 3.0)
        }
        (true, false) => (o.x + 6.0, o.x + w - 7.0, 0.0),
        (false, true) => (0.0, 0.0, o.x + 6.0),
        (false, false) => return None,
    };
    if show_overview {
        let rc = Rect::from_min_max(pos2(ov_left, top), pos2(ov_right, bottom));
        panel(
            &p,
            rc,
            crate::i18n::t("Linkgrabber Overview"),
            Action::HideOverview,
            &mut action,
            ui,
        );
        let s = summary;
        let size = s
            .size
            .map(crate::dialogs::dialog_size)
            .unwrap_or_else(|| "—".to_owned());
        let rows: [(&str, String); 8] = [
            ("Packages", crate::i18n::integer(s.packages as u64)),
            ("Links", crate::i18n::integer(s.links as u64)),
            ("Online", crate::i18n::integer(s.online as u64)),
            ("Failed", crate::i18n::integer(s.failed as u64)),
            ("Queued", crate::i18n::integer(s.queued as u64)),
            ("Ticked", crate::i18n::integer(s.ticked as u64)),
            ("Total size", size),
            (
                "Package",
                current
                    .map(|c| c.name.clone())
                    .unwrap_or_else(|| "—".to_owned()),
            ),
        ];
        let col_w = (rc.width() - 8.0) / 2.0;
        for (i, (label, value)) in rows.iter().enumerate() {
            let col = i % 2;
            let row = i / 2;
            let x = rc.left() + 10.0 + col as f32 * col_w;
            let y = rc.top() + 34.0 + row as f32 * 21.0;
            winui::text(&p, x, y, label, MUTED());
            let wlabel = winui::text_width(&p, label) + 6.0;
            winui::fit(
                ui,
                &p,
                x + wlabel,
                y,
                value,
                LIGHT_TEXT(),
                rc.right() - 10.0,
                ("grabberdock-ov", i),
            );
        }
    }
    if show_properties {
        let rc = Rect::from_min_max(pos2(prop_left, top), pos2(o.x + w - 7.0, bottom));
        panel(
            &p,
            rc,
            crate::i18n::t("Package Properties"),
            Action::HideProperties,
            &mut action,
            ui,
        );
        let rows: Vec<(String, String)> = match current {
            Some(c) => vec![
                ("Package".to_owned(), c.name.clone()),
                (
                    "Save to".to_owned(),
                    if c.folder.is_empty() {
                        "—".to_owned()
                    } else {
                        c.folder.clone()
                    },
                ),
                (
                    "Password".to_owned(),
                    if c.password_set {
                        "•••".to_owned()
                    } else {
                        "—".to_owned()
                    },
                ),
                (
                    "Extract when done".to_owned(),
                    if c.extract {
                        "Yes".to_owned()
                    } else {
                        "No".to_owned()
                    },
                ),
                (
                    "Delete archives".to_owned(),
                    if c.delete_archives {
                        "Yes".to_owned()
                    } else {
                        "No".to_owned()
                    },
                ),
                (
                    "Links".to_owned(),
                    format!("{} ({} ticked)", c.links, c.ticked),
                ),
            ],
            None => vec![("Selection".to_owned(), "—".to_owned())],
        };
        let summary = rows
            .iter()
            .map(|(label, value)| format!("{}: {value}", crate::i18n::t(label)))
            .collect::<Vec<_>>()
            .join(", ");
        winui::readable(
            ui,
            winui::rect(Rect::from_min_max(
                pos2(rc.left() + 6.0, rc.top() + 28.0),
                pos2(rc.right() - 6.0, rc.bottom() - 6.0),
            )),
            "grabberdock-property-values",
            &summary,
        );
        let x = rc.left() + 10.0;
        let mut y = rc.top() + 34.0;
        for (label, value) in rows {
            winui::text(&p, x, y, &label, MUTED());
            let wlabel = winui::text_width(&p, &label) + 6.0;
            winui::fit(
                ui,
                &p,
                x + wlabel,
                y,
                &value,
                LIGHT_TEXT(),
                rc.right() - 10.0,
                ("grabberdock-prop", label),
            );
            y += 21.0;
        }
    }
    action
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn speed_samples_are_throttled_and_bounded() {
        let mut meter = SpeedMeter::default();
        let at = Instant::now();
        meter.sample(1.0, at);
        meter.sample(2.0, at + Duration::from_millis(100));
        assert_eq!(meter.samples.len(), 1);
        meter.sample(3.0, at + Duration::from_millis(600));
        assert_eq!(
            meter.samples.iter().copied().collect::<Vec<_>>(),
            [1.0, 3.0]
        );
        for i in 0..(MAX_SAMPLES + 20) {
            meter.sample(i as f64, at + Duration::from_millis(1_100 + i as u64 * 500));
        }
        assert_eq!(meter.samples.len(), MAX_SAMPLES);
    }

    #[test]
    fn bad_speed_reads_as_zero() {
        let mut meter = SpeedMeter::default();
        let at = Instant::now();
        meter.sample(f64::NAN, at);
        meter.sample(-5.0, at + Duration::from_secs(1));
        assert_eq!(
            meter.samples.iter().copied().collect::<Vec<_>>(),
            [0.0, 0.0]
        );
    }

    #[test]
    fn dock_exposes_panels_values_and_named_close_buttons() {
        let ctx = egui::Context::default();
        let mut defs = egui::FontDefinitions::default();
        winui::install_fonts(&mut defs, None);
        ctx.set_fonts(defs);
        ctx.enable_accesskit();
        let input = egui::RawInput {
            screen_rect: Some(Rect::from_min_size(Pos2::ZERO, vec2(900.0, 400.0))),
            ..Default::default()
        };
        let mut out = ctx.run_ui(input, |ui| {
            let _ = dock(
                ui,
                Pos2::ZERO,
                900.0,
                10.0,
                180.0,
                &[],
                &SpeedMeter::default(),
                None,
                0,
                true,
                true,
            );
        });
        out.textures_delta.clear();
        let update = out
            .platform_output
            .accesskit_update
            .expect("AccessKit is on");
        let nodes = |role| {
            update
                .nodes
                .iter()
                .filter(|(_, node)| node.role() == role)
                .filter_map(|(_, node)| node.label())
                .map(str::to_owned)
                .collect::<Vec<_>>()
        };
        assert!(nodes(egui::Role::Group).contains(&"Download Overview".to_owned()));
        assert!(nodes(egui::Role::Button).contains(&"Close Download Overview".to_owned()));
        assert!(
            update
                .nodes
                .iter()
                .filter(|(_, node)| node.role() == egui::Role::Label)
                .filter_map(|(_, node)| node.value())
                .any(|value| value.contains("Downloads: 0"))
        );
    }
}
