def request_vote(term, candidate_id, last_log_index, last_log_term):
    return {
        "type": "request_vote",
        "term": term,
        "candidate_id": candidate_id,
        "last_log_index": last_log_index,
        "last_log_term": last_log_term,
    }


def request_vote_resp(term, vote_granted):
    return {"type": "request_vote_resp", "term": term, "vote_granted": vote_granted}


def append_entries(term, leader_id, prev_log_index, prev_log_term, entries, leader_commit):
    return {
        "type": "append_entries",
        "term": term,
        "leader_id": leader_id,
        "prev_log_index": prev_log_index,
        "prev_log_term": prev_log_term,
        "entries": entries,
        "leader_commit": leader_commit,
    }


def append_entries_resp(term, success, match_index):
    return {"type": "append_entries_resp", "term": term, "success": success, "match_index": match_index}
