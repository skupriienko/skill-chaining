#![forbid(unsafe_code)]

use std::io::{self, BufRead, Write};
use skill_chain_rs::{fuzz_fsm, has_cycle, shortest_path, toposort, FsmSpec};

fn json_escape(s: &str) -> String {
    let mut out = String::with_capacity(s.len() + 2);
    out.push('"');
    for ch in s.chars() {
        match ch {
            '"' => out.push_str("\\\""),
            '\\' => out.push_str("\\\\"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            c if (c as u32) < 0x20 => out.push(' '),
            c => out.push(c),
        }
    }
    out.push('"');
    out
}

fn extract_str(line: &str, key: &str) -> Option<String> {
    let needle = format!("\"{key}\":");
    let pos = line.find(&needle)?;
    let rest = line[pos + needle.len()..].trim_start();
    if !rest.starts_with('"') {
        return None;
    }
    let mut out = String::new();
    let mut chars = rest[1..].chars();
    while let Some(c) = chars.next() {
        if c == '\\' {
            if let Some(esc) = chars.next() {
                match esc {
                    'n' => out.push('\n'),
                    'r' => out.push('\r'),
                    't' => out.push('\t'),
                    other => out.push(other),
                }
            }
        } else if c == '"' {
            return Some(out);
        } else {
            out.push(c);
        }
    }
    None
}

fn extract_usize(line: &str, key: &str, default_val: usize) -> usize {
    let needle = format!("\"{key}\":");
    if let Some(pos) = line.find(&needle) {
        let rest = line[pos + needle.len()..].trim_start();
        let digits: String = rest.chars().take_while(|c| c.is_ascii_digit()).collect();
        if let Ok(v) = digits.parse::<usize>() {
            return v;
        }
    }
    default_val
}

fn extract_string_array(line: &str, key: &str) -> Vec<String> {
    let needle = format!("\"{key}\":");
    let Some(pos) = line.find(&needle) else { return Vec::new(); };
    let rest = line[pos + needle.len()..].trim_start();
    let Some(start_idx) = rest.find('[') else { return Vec::new(); };
    let mut depth = 0i32;
    let mut end_idx = None;
    let mut in_str = false;
    let mut esc = false;
    for (i, c) in rest[start_idx..].char_indices() {
        if in_str {
            if esc {
                esc = false;
            } else if c == '\\' {
                esc = true;
            } else if c == '"' {
                in_str = false;
            }
            continue;
        }
        match c {
            '"' => in_str = true,
            '[' => depth += 1,
            ']' => {
                depth -= 1;
                if depth == 0 {
                    end_idx = Some(start_idx + i + 1);
                    break;
                }
            }
            _ => {}
        }
    }
    let Some(end) = end_idx else { return Vec::new(); };
    let slice = &rest[start_idx + 1..end - 1];
    let mut out = Vec::new();
    let mut chars = slice.chars().peekable();
    while let Some(c) = chars.next() {
        if c == '"' {
            let mut item = String::new();
            while let Some(sc) = chars.next() {
                if sc == '\\' {
                    if let Some(ec) = chars.next() {
                        item.push(ec);
                    }
                } else if sc == '"' {
                    break;
                } else {
                    item.push(sc);
                }
            }
            out.push(item);
        }
    }
    out
}

fn extract_edges(line: &str, key: &str) -> Vec<(String, String)> {
    let flat = extract_string_array(line, key);
    let mut pairs = Vec::new();
    for chunk in flat.chunks_exact(2) {
        pairs.push((chunk[0].clone(), chunk[1].clone()));
    }
    pairs
}

fn extract_weighted_edges(line: &str, key: &str) -> Vec<(String, String, u32)> {
    let flat = extract_string_array(line, key);
    let mut triples = Vec::new();
    for chunk in flat.chunks_exact(3) {
        let cost = chunk[2].parse::<u32>().unwrap_or(100);
        triples.push((chunk[0].clone(), chunk[1].clone(), cost));
    }
    triples
}

fn handle_line(line: &str) -> String {
    let cmd = extract_str(line, "cmd").unwrap_or_default();
    match cmd.as_str() {
        "has_cycle" => {
            let nodes = extract_string_array(line, "nodes");
            let edges = extract_edges(line, "edges");
            let cyc = has_cycle(&nodes, &edges);
            format!("{{\"ok\":true,\"has_cycle\":{cyc}}}")
        }
        "toposort" => {
            let nodes = extract_string_array(line, "nodes");
            let edges = extract_edges(line, "edges");
            match toposort(&nodes, &edges) {
                Ok(ord) => {
                    let items: Vec<String> = ord.iter().map(|s| json_escape(s)).collect();
                    format!("{{\"ok\":true,\"order\":[{}],\"cyclic\":false}}", items.join(","))
                }
                Err(()) => "{\"ok\":true,\"order\":[],\"cyclic\":true}".to_string(),
            }
        }
        "shortest_path" => {
            let nodes = extract_string_array(line, "nodes");
            let edges = extract_weighted_edges(line, "edges");
            let source = extract_str(line, "source").unwrap_or_default();
            let target = extract_str(line, "target").unwrap_or_default();
            match shortest_path(&nodes, &edges, &source, &target) {
                Some(path) => {
                    let items: Vec<String> = path.iter().map(|s| json_escape(s)).collect();
                    format!("{{\"ok\":true,\"found\":true,\"path\":[{}]}}", items.join(","))
                }
                None => "{\"ok\":true,\"found\":false,\"path\":[]}".to_string(),
            }
        }
        "fuzz_fsm" => {
            let spec = FsmSpec {
                states: extract_string_array(line, "states"),
                start: extract_str(line, "start").unwrap_or_default(),
                terminals: extract_string_array(line, "terminals"),
                transitions: extract_edges(line, "transitions"),
            };
            let trials = extract_usize(line, "trials", 200);
            let seed = extract_usize(line, "seed", 42) as u64;
            let rep = fuzz_fsm(&spec, trials, seed);
            let v_items: Vec<String> = rep.violations.iter().map(|s| json_escape(s)).collect();
            format!(
                "{{\"ok\":true,\"valid\":{},\"trials\":{},\"passed_trials\":{},\"max_steps_observed\":{},\"violations\":[{}]}}",
                rep.valid,
                rep.trials,
                rep.passed_trials,
                rep.max_steps_observed,
                v_items.join(",")
            )
        }
        _ => "{\"ok\":false,\"error\":\"unknown_cmd\"}".to_string(),
    }
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    if args.iter().any(|a| a == "--self-test") {
        let cyc = has_cycle(&["a".into(), "b".into()], &[("a".into(), "b".into())]);
        println!("{{\"ok\":true,\"version\":\"0.1.0\",\"self_test_cyclic\":{cyc}}}");
        return;
    }
    if args.iter().any(|a| a == "--worker") {
        let stdin = io::stdin();
        let mut stdout = io::stdout();
        for line_res in stdin.lock().lines() {
            let Ok(line) = line_res else { break; };
            let trimmed = line.trim();
            if trimmed.is_empty() {
                continue;
            }
            let resp = handle_line(trimmed);
            let _ = writeln!(stdout, "{resp}");
            let _ = stdout.flush();
        }
        return;
    }
    println!("{{\"ok\":true,\"binary\":\"skill-chain-rs\",\"version\":\"0.1.0\"}}");
}
