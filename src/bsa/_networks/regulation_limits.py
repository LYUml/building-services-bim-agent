"""Common evidence and maximum checks. No rule dispatch or package mutation."""

from copy import copy
import math
from pathlib import Path

from .project_inputs import ProjectError
from .source_refs import file_hash as digest


def context(pack, project, *, standalone=False):
    if pack.get('schema_version') != 1 or (not standalone and not isinstance(pack.get('rules'), list)):
        raise ProjectError('supported versioned rule pack required')
    if project.get('jurisdiction') != pack.get('jurisdiction') or project.get('rule_pack') != pack.get('id'):
        raise ProjectError('explicit matching jurisdiction and pinned rule pack required')
    facts = project.get('facts', {})
    decisions = project.get('edition_decisions', {})
    if not isinstance(facts, dict) or not isinstance(decisions, dict):
        raise ProjectError('fact and edition-decision mappings required')
    return pack['sources'], facts, decisions


def identity(pack):
    """Both direct and whole-pack checks require a named scope."""
    return pack['id'], pack['jurisdiction'], pack['coverage']


def prescriptive(pack, rule, project, root, derived, *, maximum=0):
    """Apply one explicit rule without traversing the pack's other rules."""
    facts = copy(project.get('facts', {}))
    for name, value in derived.items():
        facts[name] = value
    sources, _, decisions = context(pack, project, standalone=True)
    hash(rule['id'])  # A direct rule must also be usable in the dispatcher's ID set.
    limit = dict(rule, method='prescriptive_maximum', maximum=maximum)
    row = check(limit, Path(root).resolve(), sources, facts, decisions)
    identity(pack)
    return row


def check(rule, root, sources, facts, decisions):
    def fact(name):
        value = facts.get(name)
        if not isinstance(value, dict) or not isinstance(value.get('source'), str) or not value['source'].strip():
            return None
        return value

    if rule['method'] not in ('deemed_to_satisfy_maximum', 'prescriptive_maximum'):
        raise ProjectError('unsupported rule method')
    maximum = rule.get('maximum')
    if type(maximum) not in (int, float) or not math.isfinite(maximum) or maximum < 0:
        raise ProjectError('finite nonnegative rule maximum required')
    conditions = rule.get('applicability')
    if (not isinstance(conditions, list) or not conditions
            or any(type(c.get('equals')) is not bool for c in conditions)):
        raise ProjectError('explicit Boolean applicability conditions required')
    source = sources[rule['source_id']]
    if not rule.get('clause') or not rule.get('pdf_page_1_based'):
        raise ProjectError('rule clause and page required')
    row = dict(id=rule['id'], status='pending', scope=rule['scope'], source_url=source['url'],
               source_sha256=source['sha256'], edition=source['edition'], clause=rule['clause'],
               pdf_page_1_based=rule['pdf_page_1_based'])
    reasons = []
    decision = decisions.get(rule['source_id'])
    if (not isinstance(decision, dict) or decision.get('edition') != source['edition']
            or not isinstance(decision.get('basis'), str) or not decision['basis'].strip()):
        reasons.append('edition applicability decision missing or mismatched')
    path = (root / source['cache_filename']).resolve()
    if not path.is_relative_to(root):
        raise ProjectError('source cache path escapes root')
    if not path.is_file() or digest(path) != source['sha256']:
        reasons.append('pinned official source unavailable or changed')

    applicable = True
    for condition in conditions:
        item = fact(condition['fact'])
        if item is None or type(item.get('value')) is not bool:
            reasons.append('missing sourced applicability fact: ' + condition['fact'])
        elif item['value'] is not condition['equals']:
            applicable = False
    value = fact(rule['metric'])
    if (value is None or type(value.get('value')) not in (int, float) or not math.isfinite(value['value'])
            or value['value'] < 0 or value.get('unit') != rule['unit']):
        reasons.append('missing or invalid sourced metric/unit: ' + rule['metric'])
    if reasons:
        row['reasons'] = reasons
    elif not applicable:
        row.update(status='not_applicable',
                   reasons=['outside this explicitly supported rule path; other requirements remain unresolved'])
    else:
        passed = value['value'] <= maximum
        basis = 'prescriptive limit' if rule['method'] == 'prescriptive_maximum' else 'deemed-to-satisfy path'
        row.update(status='pass' if passed else 'review_required', value=value['value'], unit=rule['unit'],
                   maximum=maximum, evidence=value['source'],
                   reasons=['selected ' + basis + ' met'] if passed else [rule['alternative_path_note']])
    return row
