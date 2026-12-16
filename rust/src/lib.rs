#![forbid(unsafe_code)]

use std::cmp::Reverse;
use std::collections::{BTreeMap, BTreeSet, BinaryHeap, VecDeque};

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct FsmSpec {
    pub states: Vec<String>,
    pub start: String,
    pub terminals: Vec<String>,
    pub transitions: Vec<(String, String)>,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct FsmFuzzReport {
    pub valid: bool,
    pub trials: usize,
    pub passed_trials: usize,
    pub max_steps_observed: usize,
    pub violations: Vec<String>,
}

/// Iterative 3-color DFS cycle detection (0=unvisited, 1=visiting, 2=visited).
pub fn has_cycle(nodes: &[String], edges: &[(String, String)]) -> bool {
    let mut adj: BTreeMap<&str, Vec<&str>> = BTreeMap::new();
    for n in nodes {
        adj.entry(n.as_str()).or_default();
    }
    for (u, v) in edges {
        adj.entry(u.as_str()).or_default().push(v.as_str());
        adj.entry(v.as_str()).or_default();
    }
    let mut state: BTreeMap<&str, u8> = BTreeMap::new();
    let keys: Vec<&str> = adj.keys().copied().collect();
    for start in keys {
        if state.get(start).copied().unwrap_or(0) != 0 {
            continue;
        }
        let mut stack: Vec<(&str, usize)> = vec![(start, 0)];
        state.insert(start, 1);
        while let Some((node, idx)) = stack.pop() {
            let neighbors = adj.get(node).map(|v| v.as_slice()).unwrap_or(&[]);
            if idx < neighbors.len() {
                let next = neighbors[idx];
                stack.push((node, idx + 1));
                match state.get(next).copied().unwrap_or(0) {
                    1 => return true,
                    0 => {
                        state.insert(next, 1);
                        stack.push((next, 0));
                    }
                    _ => {}
                }
            } else {
                state.insert(node, 2);
            }
        }
    }
    false
}

/// Deterministic lexicographic Kahn topological sort; returns Err(()) if cyclic.
pub fn toposort(nodes: &[String], edges: &[(String, String)]) -> Result<Vec<String>, ()> {
    let mut adj: BTreeMap<&str, BTreeSet<&str>> = BTreeMap::new();
    let mut indeg: BTreeMap<&str, usize> = BTreeMap::new();
    for n in nodes {
        adj.entry(n.as_str()).or_default();
        indeg.entry(n.as_str()).or_insert(0);
    }
    for (u, v) in edges {
        adj.entry(u.as_str()).or_default();
        indeg.entry(u.as_str()).or_insert(0);
        adj.entry(v.as_str()).or_default();
        indeg.entry(v.as_str()).or_insert(0);
        if adj.get_mut(u.as_str()).expect("u").insert(v.as_str()) {
            *indeg.get_mut(v.as_str()).expect("v") += 1;
        }
    }
    let mut ready: BTreeSet<&str> = indeg
        .iter()
        .filter_map(|(&k, &d)| if d == 0 { Some(k) } else { None })
        .collect();
    let mut order: Vec<String> = Vec::with_capacity(indeg.len());
    while let Some(&curr) = ready.iter().next() {
        ready.remove(curr);
        order.push(curr.to_string());
        if let Some(nbrs) = adj.get(curr) {
            for &nxt in nbrs {
                if let Some(d) = indeg.get_mut(nxt) {
                    *d -= 1;
                    if *d == 0 {
                        ready.insert(nxt);
                    }
                }
            }
        }
    }
    if order.len() != indeg.len() {
        Err(())
    } else {
        Ok(order)
    }
}

/// Deterministic Dijkstra shortest path over positive integer millicosts.
pub fn shortest_path(
    nodes: &[String],
    edges: &[(String, String, u32)],
    source: &str,
    target: &str,
) -> Option<Vec<String>> {
    if source == target && nodes.iter().any(|n| n == source) {
        return Some(vec![source.to_string()]);
    }
    let mut adj: BTreeMap<&str, Vec<(&str, u32)>> = BTreeMap::new();
    for n in nodes {
        adj.entry(n.as_str()).or_default();
    }
    for (u, v, cost) in edges {
        adj.entry(u.as_str()).or_default().push((v.as_str(), (*cost).max(1)));
        adj.entry(v.as_str()).or_default();
    }
    if !adj.contains_key(source) || !adj.contains_key(target) {
        return None;
    }
    let mut dist: BTreeMap<&str, u64> = BTreeMap::new();
    let mut prev: BTreeMap<&str, &str> = BTreeMap::new();
    let mut heap: BinaryHeap<Reverse<(u64, &str)>> = BinaryHeap::new();
    dist.insert(source, 0);
    heap.push(Reverse((0, source)));
    while let Some(Reverse((d, u))) = heap.pop() {
        if u == target {
            let mut path: Vec<String> = vec![target.to_string()];
            let mut cur = target;
            while let Some(&p) = prev.get(cur) {
                path.push(p.to_string());
                if p == source {
                    break;
                }
                cur = p;
            }
            path.reverse();
            return Some(path);
        }
        if d > dist.get(u).copied().unwrap_or(u64::MAX) {
            continue;
        }
        if let Some(nbrs) = adj.get(u) {
            for &(v, w) in nbrs {
                let nd = d.saturating_add(w as u64);
                if nd < dist.get(v).copied().unwrap_or(u64::MAX) {
                    dist.insert(v, nd);
                    prev.insert(v, u);
                    heap.push(Reverse((nd, v)));
                }
            }
        }
    }
    None
}

/// Validate the 7 StateFuzz structural invariants and run deterministic seeded random walks.
pub fn fuzz_fsm(spec: &FsmSpec, trials: usize, seed: u64) -> FsmFuzzReport {
    let mut violations: Vec<String> = Vec::new();
    let state_set: BTreeSet<&str> = spec.states.iter().map(|s| s.as_str()).collect();
    if spec.states.len() < 2 || spec.states.len() > 32 {
        violations.push(format!("states_count_out_of_range:{}", spec.states.len()));
    }
    if state_set.len() != spec.states.len() {
        violations.push("duplicate_states".to_string());
    }
    if !state_set.contains(spec.start.as_str()) {
        violations.push(format!("missing_start:{}", spec.start));
    }
    if spec.terminals.is_empty() {
        violations.push("missing_terminals".to_string());
    }
    let term_set: BTreeSet<&str> = spec.terminals.iter().map(|s| s.as_str()).collect();
    for t in &spec.terminals {
        if !state_set.contains(t.as_str()) {
            violations.push(format!("unknown_terminal:{t}"));
        }
    }
    let mut fwd: BTreeMap<&str, Vec<&str>> = BTreeMap::new();
    let mut rev: BTreeMap<&str, Vec<&str>> = BTreeMap::new();
    for s in &spec.states {
        fwd.insert(s.as_str(), Vec::new());
        rev.insert(s.as_str(), Vec::new());
    }
    for (u, v) in &spec.transitions {
        if !state_set.contains(u.as_str()) || !state_set.contains(v.as_str()) {
            violations.push(format!("unknown_edge:{u}->{v}"));
            continue;
        }
        fwd.get_mut(u.as_str()).expect("u").push(v.as_str());
        rev.get_mut(v.as_str()).expect("v").push(u.as_str());
    }
    for s in &spec.states {
        let out_len = fwd.get(s.as_str()).map(|v| v.len()).unwrap_or(0);
        if term_set.contains(s.as_str()) {
            if out_len > 0 {
                violations.push(format!("terminal_has_outgoing:{s}"));
            }
        } else if out_len == 0 {
            violations.push(format!("non_terminal_deadlock:{s}"));
        }
    }
    if state_set.contains(spec.start.as_str()) {
        let mut reachable: BTreeSet<&str> = BTreeSet::new();
        let mut q: VecDeque<&str> = VecDeque::new();
        reachable.insert(spec.start.as_str());
        q.push_back(spec.start.as_str());
        while let Some(cur) = q.pop_front() {
            if let Some(nbrs) = fwd.get(cur) {
                for &nxt in nbrs {
                    if reachable.insert(nxt) {
                        q.push_back(nxt);
                    }
                }
            }
        }
        for s in &spec.states {
            if !reachable.contains(s.as_str()) {
                violations.push(format!("unreachable_from_start:{s}"));
            }
        }
    }
    let mut can_reach_term: BTreeSet<&str> = BTreeSet::new();
    let mut rq: VecDeque<&str> = VecDeque::new();
    for &t in &term_set {
        if state_set.contains(t) && can_reach_term.insert(t) {
            rq.push_back(t);
        }
    }
    while let Some(cur) = rq.pop_front() {
        if let Some(prevs) = rev.get(cur) {
            for &p in prevs {
                if can_reach_term.insert(p) {
                    rq.push_back(p);
                }
            }
        }
    }
    for s in &spec.states {
        if !can_reach_term.contains(s.as_str()) {
            violations.push(format!("cannot_reach_terminal:{s}"));
        }
    }
    if !violations.is_empty() {
        return FsmFuzzReport {
            valid: false,
            trials,
            passed_trials: 0,
            max_steps_observed: 0,
            violations,
        };
    }

    let max_steps = (spec.states.len() * 10).max(100);
    let mut rng = if seed == 0 { 0x9E37_79B9_7F4A_7C15 } else { seed };
    let mut passed_trials = 0usize;
    let mut max_steps_observed = 0usize;
    for _ in 0..trials {
        let mut cur = spec.start.as_str();
        let mut steps = 0usize;
        while !term_set.contains(cur) && steps < max_steps {
            let nbrs = fwd.get(cur).expect("cur");
            if nbrs.is_empty() {
                break;
            }
            rng ^= rng << 13;
            rng ^= rng >> 7;
            rng ^= rng << 17;
            let idx = (rng as usize) % nbrs.len();
            cur = nbrs[idx];
            steps += 1;
        }
        if steps > max_steps_observed {
            max_steps_observed = steps;
        }
        if term_set.contains(cur) {
            passed_trials += 1;
        }
    }
    FsmFuzzReport {
        valid: passed_trials == trials,
        trials,
        passed_trials,
        max_steps_observed,
        violations,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_cycle_and_toposort() {
        let nodes = vec!["a".into(), "b".into(), "c".into()];
        let dag = vec![("a".into(), "b".into()), ("b".into(), "c".into())];
        assert!(!has_cycle(&nodes, &dag));
        assert_eq!(toposort(&nodes, &dag), Ok(vec!["a".into(), "b".into(), "c".into()]));
        let cyc = vec![("a".into(), "b".into()), ("b".into(), "a".into())];
        assert!(has_cycle(&nodes, &cyc));
        assert!(toposort(&nodes, &cyc).is_err());
    }

    #[test]
    fn test_shortest_path_mesh() {
        let nodes = vec!["a".into(), "b".into(), "c".into(), "d".into()];
        let edges = vec![
            ("a".into(), "b".into(), 100),
            ("b".into(), "d".into(), 100),
            ("a".into(), "c".into(), 50),
            ("c".into(), "d".into(), 400),
        ];
        let path = shortest_path(&nodes, &edges, "a", "d");
        assert_eq!(path, Some(vec!["a".into(), "b".into(), "d".into()]));
    }

    #[test]
    fn test_fuzz_fsm_valid_and_invalid() {
        let valid = FsmSpec {
            states: vec!["s0".into(), "s1".into(), "done".into()],
            start: "s0".into(),
            terminals: vec!["done".into()],
            transitions: vec![("s0".into(), "s1".into()), ("s1".into(), "done".into())],
        };
        let rep = fuzz_fsm(&valid, 100, 42);
        assert!(rep.valid);
        assert_eq!(rep.passed_trials, 100);
        let invalid = FsmSpec {
            states: vec!["s0".into(), "dead".into(), "done".into()],
            start: "s0".into(),
            terminals: vec!["done".into()],
            transitions: vec![("s0".into(), "dead".into())],
        };
        let bad = fuzz_fsm(&invalid, 50, 1);
        assert!(!bad.valid);
        assert!(!bad.violations.is_empty());
    }
}
