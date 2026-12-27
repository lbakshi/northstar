// Northstar software cockpit. One JSON request per frame, no GPU or device access.
use base64::{engine::general_purpose::STANDARD, Engine};
use fontdue::{Font, Metrics};
use serde_json::{json, Value};
use std::{
    collections::HashMap,
    io::{self, BufRead, Write},
};
const W: usize = 1200;
const H: usize = 820;
const BG: u32 = 0xe8edef;
const PAPER: u32 = 0xffffff;
const INK: u32 = 0x132b37;
const SUB: u32 = 0x476273;
const OK: u32 = 0x006449;
const BAD: u32 = 0xa91d38;
const WARN: u32 = 0x944700;
struct Screen {
    font: Font,
    glyphs: HashMap<(char, usize), (Metrics, Vec<u8>)>,
    rgb: Vec<u8>,
    buttons: Value,
}
impl Screen {
    fn rect(&mut self, x: usize, y: usize, w: usize, h: usize, c: u32) {
        let rgb = c.to_be_bytes();
        for row in self.rgb.chunks_exact_mut(W * 3).skip(y).take(h) {
            for p in row.chunks_exact_mut(3).skip(x).take(w) {
                p.copy_from_slice(&rgb[1..]);
            }
        }
    }
    fn label(&mut self, x: usize, y: usize, size: usize, color: u32, s: &str) {
        let mut left = x as i32;
        let rgb = color.to_be_bytes();
        for ch in s.chars() {
            let (m, alpha) = self
                .glyphs
                .entry((ch, size))
                .or_insert_with(|| self.font.rasterize(ch, size as f32));
            let top = (y + size) as i32 - m.ymin - m.height as i32;
            if left + m.width as i32 >= W as i32 {
                break;
            }
            for (i, a) in alpha.iter().enumerate() {
                let px = left + m.xmin + (i % m.width) as i32;
                let py = top + (i / m.width) as i32;
                if *a == 0 || px < 0 || py < 0 || px >= W as i32 || py >= H as i32 {
                    continue;
                }
                let k = (py as usize * W + px as usize) * 3;
                for j in 0..3 {
                    let a = *a as u32;
                    self.rgb[k + j] =
                        ((rgb[j + 1] as u32 * a + self.rgb[k + j] as u32 * (255 - a)) / 255) as u8;
                }
            }
            left += m.advance_width.round() as i32;
        }
    }
    fn button(
        &mut self,
        x: usize,
        y: usize,
        w: usize,
        key: &str,
        title: &str,
        on: bool,
        color: u32,
    ) {
        self.rect(x, y, w, 42, if on { color } else { 0xd6dfe4 });
        self.label(x + 12, y + 10, 16, if on { PAPER } else { SUB }, title);
        if on {
            self.buttons[key] = json!([x, y, w, 42]);
        }
    }
    fn photo(&mut self, data: &str) -> bool {
        let Some(encoded) = data.strip_prefix("data:image/jpeg;base64,") else {
            return false;
        };
        let Ok(bytes) = STANDARD.decode(encoded) else {
            return false;
        };
        let mut d = jpeg_decoder::Decoder::new(&bytes[..]);
        d.set_max_decoding_buffer_size(8000000);
        let Ok(pic) = d.decode() else { return false };
        let info = d.info().unwrap();
        let (w, h) = (info.width as usize, info.height as usize);
        if w == 0 || h == 0 || pic.len() != w * h * 3 || w * 3 != h * 4 {
            return false;
        }
        // Preserve calibrated screenshot coordinates for the existing wrist experiments.
        for y in 0..388 {
            let src = (y * h / 388) * w;
            let dst = ((y + 111) * W + 216) * 3;
            for x in 0..518 {
                let a = (src + x * w / 518) * 3;
                self.rgb[dst + x * 3..dst + x * 3 + 3].copy_from_slice(&pic[a..a + 3]);
            }
        }
        true
    }
    fn draw(&mut self, v: &Value) -> Value {
        self.buttons = json!({});
        self.rect(0, 0, W, H, BG);
        self.rect(0, 0, W, 62, INK);
        self.label(22, 14, 24, PAPER, "NORTHSTAR");
        self.label(218, 19, 16, 0xb5d6ce, "ASTRA  /  SO-101    •    PI LOCAL");
        let s = |k: &str| v[k].as_str().unwrap_or("");
        let on = |k: &str| v[k] == true;
        self.label(585, 16, 19, PAPER, s("owner"));
        self.button(988, 10, 192, "stop", "STOP PROGRESSION", on("canStop"), BAD);
        self.rect(20, 78, 170, 430, PAPER);
        self.rect(197, 78, 556, 430, INK);
        let good = self.photo(s("image"));
        let live = good && on("fresh");
        self.label(
            214,
            84,
            14,
            if live { 0x9cf0ca } else { 0xffbd98 },
            if live {
                "WRIST   /   LIVE"
            } else {
                "WRIST   /   UNAVAILABLE OR STALE"
            },
        );
        self.label(544, 84, 14, PAPER, s("time"));
        if !good {
            self.label(315, 275, 20, PAPER, "NO VALID CAMERA FRAME")
        }
        self.label(34, 94, 14, SUB, "CONTROLLER");
        self.label(
            34,
            119,
            18,
            if live && on("clear") { OK } else { BAD },
            s("state"),
        );
        for (i, (name, k)) in [
            ("FRAME AGE", "age"),
            ("PAIR SKEW", "skew"),
            ("SWEEP", "sweep"),
            ("TORQUE", "torque"),
            ("INTERLOCKS", "health"),
        ]
        .iter()
        .enumerate()
        {
            let y = 163 + i * 55;
            self.label(34, y, 13, SUB, name);
            self.label(
                34,
                y + 19,
                16,
                if (i < 2 && !live) || (i >= 3 && !on("clear")) {
                    BAD
                } else {
                    INK
                },
                s(k),
            );
        }
        self.rect(20, 521, 733, 275, PAPER);
        for (i, t) in [
            "JOINT", "NOW", "GOAL", "DELTA", "LOAD", "°C", "RAW I", "DRIVE",
        ]
        .iter()
        .enumerate()
        {
            self.label([35, 204, 284, 364, 456, 534, 595, 676][i], 534, 14, SUB, t);
        }
        for (i, row) in v["joints"].as_array().unwrap().iter().enumerate() {
            let y = 565 + i * 36;
            if i % 2 == 0 {
                self.rect(26, y - 5, 720, 34, 0xf0f5f5)
            }
            for (j, val) in row.as_array().unwrap().iter().enumerate() {
                self.label(
                    [35, 204, 284, 364, 456, 534, 595, 676][j],
                    y,
                    16,
                    if v["alarms"][i] == true { BAD } else { INK },
                    val.as_str().unwrap(),
                );
            }
        }
        self.rect(767, 78, 413, 718, PAPER);
        self.label(784, 93, 19, INK, "SEQUENCE");
        self.label(963, 98, 14, SUB, s("count"));
        self.label(
            784,
            134,
            14,
            SUB,
            " #   PAN   LIFT  ELBOW  FLEX  ROLL  GRIP",
        );
        for (i, row) in v["rows"].as_array().unwrap().iter().enumerate() {
            let y = 165 + i * 26;
            if i % 2 == 0 {
                self.rect(777, y - 2, 392, 25, 0xeef3f5)
            }
            self.label(784, y, 15, INK, row.as_str().unwrap());
        }
        self.button(782, 327, 115, "prev", "< Prev", on("prev"), SUB);
        self.button(907, 327, 115, "next", "Next >", on("next"), SUB);
        self.button(1032, 327, 130, "clear", "Clear", on("edit"), SUB);
        self.label(784, 390, 14, SUB, "BASE XYZ   /   mm       TOOL + ARDUCAM");
        for (i, line) in v["path"].as_array().unwrap().iter().enumerate() {
            self.label(784, 414 + 19 * i, 14, INK, line.as_str().unwrap());
        }
        self.label(784, 531, 14, INK, s("mapText"));
        self.button(
            32,
            459,
            143,
            "resetPins",
            "Clear pins",
            on("resetPins"),
            SUB,
        );
        self.label(
            784,
            555,
            14,
            WARN,
            "Unmapped gaps • verify clearance visually",
        );
        self.rect(782, 586, 380, 1, BG);
        for (i, line) in v["notes"]
            .as_array()
            .unwrap()
            .iter()
            .take(if on("stopped") { 5 } else { 6 })
            .enumerate()
        {
            self.label(
                784,
                588 + i * 17,
                14,
                if on("warning") || !live { BAD } else { INK },
                line.as_str().unwrap(),
            );
        }
        if on("stopped") {
            self.button(782, 676, 182, "resume", "Resume", live && on("resume"), OK);
            self.button(
                975,
                676,
                187,
                "match",
                s("matchLabel"),
                live && on("match"),
                WARN,
            );
        } else {
            self.button(
                782,
                732,
                182,
                "preview",
                "Preview path",
                live && on("preview"),
                INK,
            );
            self.button(975, 732, 187, "send", "Send", live && on("send"), OK);
        }
        let mut jpg = Vec::with_capacity(150000);
        jpeg_encoder::Encoder::new(&mut jpg, 87)
            .encode(&self.rgb, W as u16, H as u16, jpeg_encoder::ColorType::Rgb)
            .unwrap();
        json!({"buttons":self.buttons,"valid":good,"image":STANDARD.encode(jpg)})
    }
}
fn main() {
    let data = std::fs::read("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf").unwrap();
    let mut screen = Screen {
        font: Font::from_bytes(data, Default::default()).unwrap(),
        glyphs: HashMap::new(),
        rgb: vec![0; W * H * 3],
        buttons: json!({}),
    };
    let mut out = io::stdout().lock();
    for line in io::stdin().lock().lines() {
        let request = serde_json::from_str(&line.unwrap()).unwrap();
        writeln!(out, "{}", screen.draw(&request)).unwrap();
        out.flush().unwrap();
    }
}
