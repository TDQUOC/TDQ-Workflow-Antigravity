use crate::storage::now_iso_utc;
use regex::Regex;
use std::sync::OnceLock;
use std::time::{SystemTime, UNIX_EPOCH};

pub(super) fn civil_to_unix_secs(year: i64, month: i64, day: i64, hour: i64, min: i64, sec: i64) -> i64 {
    let y = year - if month <= 2 { 1 } else { 0 };
    let era = if y >= 0 { y } else { y - 399 } / 400;
    let yoe = y - era * 400;
    let m_adj = month + if month > 2 { -3 } else { 9 };
    let doy = (153 * m_adj + 2) / 5 + day - 1;
    let doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    let days = era * 146_097 + doe - 719_468;
    days * 86_400 + hour * 3600 + min * 60 + sec
}

#[cfg(unix)]
pub(super) fn local_tm_from_epoch(epoch: i64) -> Option<(i32, i32, i32, i32, i32, i32)> {
    #[repr(C)]
    struct Tm {
        tm_sec: i32,
        tm_min: i32,
        tm_hour: i32,
        tm_mday: i32,
        tm_mon: i32,
        tm_year: i32,
        tm_wday: i32,
        tm_yday: i32,
        tm_isdst: i32,
        _pad: [usize; 4],
    }
    extern "C" {
        fn localtime_r(timep: *const std::ffi::c_long, result: *mut Tm) -> *mut Tm;
    }
    let t = std::ffi::c_long::try_from(epoch).ok()?;
    let mut tm = Tm {
        tm_sec: 0,
        tm_min: 0,
        tm_hour: 0,
        tm_mday: 1,
        tm_mon: 0,
        tm_year: 70,
        tm_wday: 0,
        tm_yday: 0,
        tm_isdst: 0,
        _pad: [0; 4],
    };
    let ptr = unsafe { localtime_r(&t, &mut tm) };
    if ptr.is_null() {
        return None;
    }
    Some((tm.tm_year + 1900, tm.tm_mon + 1, tm.tm_mday, tm.tm_hour, tm.tm_min, tm.tm_sec.clamp(0, 59)))
}

#[cfg(windows)]
pub(super) fn local_tm_from_epoch(epoch: i64) -> Option<(i32, i32, i32, i32, i32, i32)> {
    #[repr(C)]
    struct Tm {
        tm_sec: i32,
        tm_min: i32,
        tm_hour: i32,
        tm_mday: i32,
        tm_mon: i32,
        tm_year: i32,
        tm_wday: i32,
        tm_yday: i32,
        tm_isdst: i32,
    }
    extern "C" {
        fn _localtime64_s(result: *mut Tm, timep: *const i64) -> i32;
    }
    let mut tm = Tm {
        tm_sec: 0,
        tm_min: 0,
        tm_hour: 0,
        tm_mday: 1,
        tm_mon: 0,
        tm_year: 70,
        tm_wday: 0,
        tm_yday: 0,
        tm_isdst: 0,
    };
    if unsafe { _localtime64_s(&mut tm, &epoch) } != 0 {
        return None;
    }
    Some((tm.tm_year + 1900, tm.tm_mon + 1, tm.tm_mday, tm.tm_hour, tm.tm_min, tm.tm_sec.clamp(0, 59)))
}

#[cfg(not(any(unix, windows)))]
pub(super) fn local_tm_from_epoch(_epoch: i64) -> Option<(i32, i32, i32, i32, i32, i32)> {
    None
}

pub(super) fn format_iso_offset_at(epoch: i64) -> Option<String> {
    let (year, month, day, hour, min, sec) = local_tm_from_epoch(epoch)?;
    let local_secs = civil_to_unix_secs(
        i64::from(year),
        i64::from(month),
        i64::from(day),
        i64::from(hour),
        i64::from(min),
        i64::from(sec),
    );
    let offset_secs = local_secs - epoch;
    let sign = if offset_secs >= 0 { '+' } else { '-' };
    let total_mins = (offset_secs + if offset_secs >= 0 { 30 } else { -30 }) / 60;
    let abs_mins = total_mins.unsigned_abs();
    Some(format!(
        "{:04}-{:02}-{:02}T{:02}:{:02}:{:02}{}{:02}:{:02}",
        year, month, day, hour, min, sec, sign, abs_mins / 60, abs_mins % 60
    ))
}

pub(super) fn now_iso_offset() -> String {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .ok()
        .map(|d| d.as_secs() as i64)
        .and_then(format_iso_offset_at)
        .unwrap_or_else(|| now_iso_utc().replacen('Z', "+00:00", 1))
}


pub(super) fn parse_iso_epoch_tz_aware(raw: &str) -> Option<f64> {
    let s = raw.trim();
    let base = crate::storage::parse_iso_utc_epoch(s)? as i64;
    let mut tail = &s[19..];
    if tail.starts_with('.') {
        let end = tail[1..].find(|c: char| !c.is_ascii_digit()).map(|i| i + 1).unwrap_or(tail.len());
        tail = &tail[end..];
    }
    let offset_secs = if tail.is_empty() || tail.starts_with('Z') || tail.starts_with('z') {
        0i64
    } else if tail.len() >= 6 && (tail.starts_with('+') || tail.starts_with('-')) && &tail[3..4] == ":" {
        let sign = if tail.starts_with('-') { -1 } else { 1 };
        let hh = tail[1..3].parse::<i64>().ok()?;
        let mm = tail[4..6].parse::<i64>().ok()?;
        sign * (hh * 3600 + mm * 60)
    } else {
        0i64
    };
    Some((base - offset_secs) as f64)
}


pub(super) fn is_valid_date(y: i32, m: u32, d: u32) -> bool {
    if !(1..=12).contains(&m) || d == 0 {
        return false;
    }
    let leap = (y % 4 == 0 && y % 100 != 0) || (y % 400 == 0);
    let max_d = match m {
        1 | 3 | 5 | 7 | 8 | 10 | 12 => 31,
        4 | 6 | 9 | 11 => 30,
        2 => if leap { 29 } else { 28 },
        _ => return false,
    };
    d <= max_d
}

pub(super) fn parse_slug(slug: &str) -> Option<(String, Option<String>, String)> {
    static RE: OnceLock<Regex> = OnceLock::new();
    let re = RE.get_or_init(|| Regex::new(r"^(\d{4})-(\d{2})-(\d{2})-(.+)$").unwrap());
    let caps = re.captures(slug.trim())?;
    let y: i32 = caps[1].parse().ok()?;
    let m: u32 = caps[2].parse().ok()?;
    let d: u32 = caps[3].parse().ok()?;
    if !is_valid_date(y, m, d) {
        return None;
    }
    let ngay = format!("{:04}-{:02}-{:02}", y, m, d);
    let rest = &caps[4];
    if let Some((head, tail)) = rest.split_once('-') {
        if head.len() == 4 && head.bytes().all(|b| b.is_ascii_digit()) && !tail.is_empty() {
            let hh: u32 = head[..2].parse().ok()?;
            let mm: u32 = head[2..].parse().ok()?;
            if hh <= 23 && mm <= 59 {
                return Some((ngay, Some(head.to_string()), tail.to_string()));
            }
        }
    }
    Some((ngay, None, rest.to_string()))
}

