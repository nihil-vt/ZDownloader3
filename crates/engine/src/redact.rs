//! Redact credentials from text that may reach logs, the interface or a crash report.
//!
//! This is deliberately conservative: ordinary words such as "token bucket" stay as they are;
//! only URL credentials, secret-looking query/form/JSON fields, authentication headers, helper
//! password/token flags and bearer tokens are hidden.

use url::{Url, form_urlencoded};

/// Redact one address. A non-address is treated as arbitrary text.
pub fn url(input: &str) -> String {
    let Ok(mut parsed) = Url::parse(input) else {
        return redact_non_urls(input);
    };
    if parsed.password().is_some() {
        let _ = parsed.set_password(Some("***"));
    }
    if let Some(query) = parsed.query() {
        let pairs = form_urlencoded::parse(query.as_bytes()).collect::<Vec<_>>();
        if pairs.iter().any(|(key, _)| secret_key(key)) {
            let mut out = form_urlencoded::Serializer::new(String::new());
            for (key, value) in pairs {
                out.append_pair(&key, if secret_key(&key) { "***" } else { &value });
            }
            parsed.set_query(Some(&out.finish()));
        }
    }
    if let Some(fragment) = parsed.fragment() {
        let pairs = form_urlencoded::parse(fragment.as_bytes()).collect::<Vec<_>>();
        if pairs.iter().any(|(key, _)| secret_key(key)) {
            let mut out = form_urlencoded::Serializer::new(String::new());
            for (key, value) in pairs {
                out.append_pair(&key, if secret_key(&key) { "***" } else { &value });
            }
            parsed.set_fragment(Some(&out.finish()));
        }
    }
    parsed.to_string()
}

/// Redact credentials in arbitrary text, including addresses embedded in a sentence.
pub fn text(input: &str) -> String {
    let mut out = String::with_capacity(input.len());
    let mut copied = 0;
    let mut from = 0;
    while let Some((start, end)) = next_url(input, from) {
        out.push_str(&input[copied..start]);
        let candidate = &input[start..end];
        if Url::parse(candidate).is_ok() {
            out.push_str(&url(candidate));
        } else {
            out.push_str(candidate);
        }
        copied = end;
        from = end;
    }
    out.push_str(&input[copied..]);
    redact_non_urls(&out)
}

fn redact_non_urls(input: &str) -> String {
    let out = redact_assignments(input);
    let out = redact_flags(&out);
    redact_bearer(&out)
}

fn secret_key(key: &str) -> bool {
    let key = key.to_ascii_lowercase().replace(['-', '.'], "_");
    const EXACT: &[&str] = &[
        "token",
        "access_token",
        "refresh_token",
        "id_token",
        "auth_token",
        "oauth_token",
        "device_code",
        "auth_code",
        "oauth_code",
        "api_key",
        "apikey",
        "key",
        "client_secret",
        "secret",
        "password",
        "passwd",
        "pwd",
        "pass",
        "authorization",
        "auth",
        "cookie",
        "set_cookie",
        "session",
        "sessionid",
        "session_id",
        "sid",
        "credential",
        "credentials",
        "sig",
        "signature",
        "x_amz_signature",
        "x_amz_credential",
        "x_goog_signature",
        "x_goog_credential",
        "key_pair_id",
    ];
    EXACT.contains(&key.as_str())
        || key.ends_with("_token")
        || key.ends_with("_secret")
        || key.ends_with("_password")
        || key.ends_with("_passwd")
}

fn header_key(key: &str) -> bool {
    let key = key.to_ascii_lowercase().replace('-', "_");
    matches!(
        key.as_str(),
        "authorization" | "proxy_authorization" | "cookie" | "set_cookie"
    )
}

fn key_byte(b: u8) -> bool {
    b.is_ascii_alphanumeric() || matches!(b, b'_' | b'-' | b'.')
}

fn value_end(b: u8) -> bool {
    b.is_ascii_whitespace() || matches!(b, b'&' | b';' | b',' | b'"' | b'\'' | b')' | b'}' | b']')
}

fn quoted_end(bytes: &[u8], start: usize, quote: u8) -> usize {
    let mut i = start;
    while i < bytes.len() {
        if bytes[i] == b'\\' {
            i = (i + 2).min(bytes.len());
        } else if bytes[i] == quote {
            return i;
        } else {
            i += 1;
        }
    }
    bytes.len()
}

fn redact_assignments(input: &str) -> String {
    let bytes = input.as_bytes();
    let mut out = String::with_capacity(input.len());
    let mut copied = 0;
    let mut i = 0;
    while i < bytes.len() {
        if !bytes[i].is_ascii_alphabetic() {
            i += 1;
            continue;
        }
        let start = i;
        while i < bytes.len() && key_byte(bytes[i]) {
            i += 1;
        }
        let key = &input[start..i];
        if !secret_key(key) {
            continue;
        }
        let mut j = i;
        if j < bytes.len() && matches!(bytes[j], b'"' | b'\'') {
            j += 1;
        }
        while j < bytes.len() && bytes[j].is_ascii_whitespace() {
            j += 1;
        }
        if j >= bytes.len() || !matches!(bytes[j], b'=' | b':') {
            continue;
        }
        j += 1;
        while j < bytes.len() && bytes[j].is_ascii_whitespace() {
            j += 1;
        }
        let quote = matches!(bytes.get(j), Some(b'"' | b'\'')).then_some(bytes[j]);
        if quote.is_some() {
            j += 1;
        }
        let value_start = j;
        let value_end = if let Some(quote) = quote {
            quoted_end(bytes, j, quote)
        } else if header_key(key) {
            (j..bytes.len())
                .find(|&at| matches!(bytes[at], b'\r' | b'\n'))
                .unwrap_or(bytes.len())
        } else {
            (j..bytes.len())
                .find(|&at| value_end(bytes[at]))
                .unwrap_or(bytes.len())
        };
        if value_end > value_start {
            out.push_str(&input[copied..value_start]);
            out.push_str("***");
            copied = value_end;
            i = value_end;
        }
    }
    out.push_str(&input[copied..]);
    out
}

fn redact_flags(input: &str) -> String {
    let bytes = input.as_bytes();
    let mut out = String::with_capacity(input.len());
    let mut copied = 0;
    let mut i = 0;
    while i + 1 < bytes.len() {
        if bytes[i] != b'-' || bytes[i + 1] != b'-' {
            i += 1;
            continue;
        }
        let start = i + 2;
        if start >= bytes.len() || !bytes[start].is_ascii_alphabetic() {
            i += 2;
            continue;
        }
        let mut end = start;
        while end < bytes.len() && key_byte(bytes[end]) {
            end += 1;
        }
        if !secret_key(&input[start..end]) {
            i = end;
            continue;
        }
        let mut j = end;
        if j < bytes.len() && bytes[j] == b'=' {
            j += 1;
        } else if j >= bytes.len() || !bytes[j].is_ascii_whitespace() {
            i = end;
            continue;
        }
        while j < bytes.len() && bytes[j].is_ascii_whitespace() {
            j += 1;
        }
        let quote = matches!(bytes.get(j), Some(b'"' | b'\'')).then_some(bytes[j]);
        if quote.is_some() {
            j += 1;
        }
        let value_start = j;
        let value_end = if let Some(quote) = quote {
            quoted_end(bytes, j, quote)
        } else {
            (j..bytes.len())
                .find(|&at| bytes[at].is_ascii_whitespace() || matches!(bytes[at], b',' | b')'))
                .unwrap_or(bytes.len())
        };
        if value_end > value_start {
            out.push_str(&input[copied..value_start]);
            out.push_str("***");
            copied = value_end;
            i = value_end;
        } else {
            i = end;
        }
    }
    out.push_str(&input[copied..]);
    out
}

fn redact_bearer(input: &str) -> String {
    const NEEDLE: &[u8] = b"bearer ";
    let bytes = input.as_bytes();
    let mut out = String::with_capacity(input.len());
    let mut copied = 0;
    let mut i = 0;
    while i + NEEDLE.len() <= bytes.len() {
        if bytes[i..i + NEEDLE.len()].eq_ignore_ascii_case(NEEDLE) {
            let start = i + NEEDLE.len();
            let end = (start..bytes.len())
                .find(|&at| {
                    bytes[at].is_ascii_whitespace()
                        || matches!(bytes[at], b'"' | b'\'' | b')' | b'}')
                })
                .unwrap_or(bytes.len());
            if end > start {
                out.push_str(&input[copied..start]);
                out.push_str("***");
                copied = end;
                i = end;
                continue;
            }
        }
        i += 1;
    }
    out.push_str(&input[copied..]);
    out
}

fn next_url(input: &str, from: usize) -> Option<(usize, usize)> {
    const SCHEMES: &[&str] = &["http://", "https://", "ftp://"];
    let lower = input[from..].to_ascii_lowercase();
    let start = SCHEMES
        .iter()
        .filter_map(|scheme| lower.find(scheme))
        .min()?
        + from;
    let bytes = input.as_bytes();
    let mut end = start;
    while end < bytes.len()
        && !bytes[end].is_ascii_whitespace()
        && !matches!(bytes[end], b'<' | b'>' | b'"' | b'\'' | b'`' | b')')
    {
        end += 1;
    }
    while end > start && matches!(bytes[end - 1], b'.' | b',' | b';' | b':' | b'!' | b'?') {
        end -= 1;
    }
    Some((start, end))
}

#[cfg(test)]
mod tests {
    use super::{text, url};

    #[test]
    fn addresses_hide_userinfo_query_and_fragment_secrets() {
        let got = url(
            "https://user:secret@example.test/file?token=abc&name=a%20b#access_token=xyz&state=ok",
        );
        assert!(got.contains("user:***@"), "{got}");
        assert!(got.contains("token=***"), "{got}");
        assert!(got.contains("name=a+b"), "{got}");
        assert!(got.contains("access_token=***"), "{got}");
        assert!(got.contains("state=ok"), "{got}");
        assert!(
            !got.contains("secret") && !got.contains("abc") && !got.contains("xyz"),
            "{got}"
        );
    }

    #[test]
    fn arbitrary_text_hides_headers_json_form_flags_and_bearers() {
        let input = "Authorization: Bearer abc.def\nCookie: sid=42; theme=dark\n\
                     {\"password\":\"hunter2\",\"token\":\"xyz\",\"name\":\"ok\"}\n\
                     password=hunter2&user=bob --password 'top secret' --api-key=abc123\n\
                     bare bearer eyJhbGciOiJIUzI1NiJ9.payload.signature";
        let got = text(input);
        for secret in [
            "abc.def",
            "sid=42",
            "hunter2",
            "xyz",
            "top secret",
            "abc123",
            "eyJhbGciOiJIUzI1NiJ9.payload.signature",
        ] {
            assert!(!got.contains(secret), "{secret} survived in {got}");
        }
        assert!(got.contains("\"name\":\"ok\""), "{got}");
        assert!(got.contains("user=bob"), "{got}");
    }

    #[test]
    fn embedded_addresses_are_hidden_without_eating_the_sentence() {
        let got = text("failed at https://x.test/dl?token=abc&name=file, retry later");
        assert_eq!(
            got,
            "failed at https://x.test/dl?token=***&name=file, retry later"
        );
    }

    #[test]
    fn ordinary_words_stay_readable() {
        let input = "token bucket limiter; the monkey ate a key; Basic principles";
        assert_eq!(text(input), input);
    }

    #[test]
    fn escaped_quotes_do_not_end_a_secret_early() {
        let got = text(r#"{"password":"sec\"ret","name":"ok"}"#);
        assert_eq!(got, r#"{"password":"***","name":"ok"}"#);
    }
}
