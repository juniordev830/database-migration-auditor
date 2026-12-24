"""Static SQL migration risk review; NEVER executes database commands."""
from __future__ import annotations
import argparse
import json
import re
from pathlib import Path
from input_files import read_regular
from report_paths import artifact_uri
from sql_lexer import split_statements, redact_literals, top_level_keyword_index

HIGH = [
    (re.compile(r'^DROP\s+(?:TABLE|DATABASE|SCHEMA)\b', re.I), 'destructive drop'),
    (re.compile(r'^TRUNCATE\b', re.I), 'table truncation'),
    (re.compile(r'^ALTER\s+TABLE\b.*\bDROP\s+COLUMN\b', re.I|re.S), 'column removal'),
]
LOW = re.compile(r'^CREATE\s+(?:TABLE|INDEX|SCHEMA)\b', re.I)


def sarif_report(findings: list[dict[str, str]], artifact: str) -> dict:
    """Convert audit findings to SARIF for CI code-scanning annotations."""
    levels = {'high': 'error', 'medium': 'warning', 'low': 'note'}
    rules = {}
    results = []
    for finding in findings:
        rule_id = 'SQL-' + re.sub(r'[^A-Z0-9]+', '-', finding['reason'].upper()).strip('-')
        rules.setdefault(rule_id, {
            'id': rule_id,
            'shortDescription': {'text': finding['reason']},
            'defaultConfiguration': {'level': levels[finding['severity']]},
        })
        results.append({
            'ruleId': rule_id,
            'level': levels[finding['severity']],
            'message': {'text': finding['reason']},
            'locations': [{
                'physicalLocation': {
                    'artifactLocation': {'uri': artifact_uri(artifact)},
                    'region': {'startLine': int(finding.get('line', 1))},
                }
            }],
        })
    return {
        '$schema': 'https://json.schemastore.org/sarif-2.1.0.json',
        'version': '2.1.0',
        'runs': [{
            'tool': {'driver': {'name': 'database-migration-auditor', 'rules': list(rules.values())}},
            'results': results,
        }],
    }

def audit(sql: str) -> list[dict[str,str]]:
    # Use the shared lexer: comments and quoted semicolons must not hide SQL.
    result=[]
    for statement in split_statements(sql):
        # Classification uses the full token stream, not the truncated preview.
        # Quoted identifiers and literal values must not masquerade as keywords.
        normalized = ' '.join(token.upper if token.kind == 'WORD' else '?' for token in statement.tokens)
        matched=next((reason for pattern,reason in HIGH if pattern.search(normalized)),None)
        # A subquery's predicate cannot constrain the surrounding mutation.
        if matched is None and top_level_keyword_index(statement.tokens, "WHERE") is None:
            if re.match(r"^DELETE\s+FROM\b", normalized):
                matched = "delete without WHERE"
            elif re.match(r"^UPDATE\b", normalized):
                matched = "update without WHERE"
        if matched: severity,reason='high',matched
        elif LOW.search(normalized): severity,reason='low','create-only statement'
        else: severity,reason='medium','manual review required'
        result.append({'severity':severity,'reason':reason,'statement':redact_literals(statement, limit=160), 'line':statement.line})
    return result

MAX_SQL_BYTES = 5 * 1024 * 1024


def main():
    cli=argparse.ArgumentParser(description='Read-only SQL migration audit')
    cli.add_argument('file', help='SQL migration file')
    cli.add_argument('--fail-on', choices=('high', 'medium', 'low', 'none'), default='high',
                     help='minimum severity that causes exit code 2 (default: high)')
    cli.add_argument('--format', choices=('json', 'summary', 'sarif', 'counts'), default='json',
                     help='output format (default: json)')
    cli.add_argument('--report-min-severity', choices=('high', 'medium', 'low'), default='low',
                     help='minimum severity shown in the report (default: low; does not affect exit code)')
    args=cli.parse_args()
    try:
        raw, _ = read_regular(Path(args.file), MAX_SQL_BYTES)
        if len(raw) > MAX_SQL_BYTES:
            raise ValueError('migration file exceeds 5 MiB safety limit')
        sql = raw.decode('utf-8-sig')
    except (OSError, UnicodeError, ValueError) as error:
        cli.error('cannot read migration file; check input and size' if args.format == 'counts'
                  else f'cannot read migration file: {error}')
    try:
        findings=audit(sql)
    except ValueError as error:
        cli.error('cannot parse migration file' if args.format == 'counts'
                  else f'cannot parse migration file: {error}')
    severities={'high': 3, 'medium': 2, 'low': 1}
    report_threshold = severities[args.report_min_severity]
    visible = [f for f in findings if severities[f['severity']] >= report_threshold]
    counts={level:sum(f['severity']==level for f in visible) for level in ('high', 'medium', 'low')}
    if args.format == 'json':
        print(json.dumps({'findings':visible,'high_risk':counts['high']},indent=2))
    elif args.format == 'counts':
        print(json.dumps({'version': 1, 'total': len(visible), 'counts': counts}, indent=2))
    elif args.format == 'sarif':
        print(json.dumps(sarif_report(visible, str(Path(args.file))), indent=2))
    else:
        print(f"Total: {len(visible)} | High: {counts['high']} | Medium: {counts['medium']} | Low: {counts['low']}")
        for finding in visible:
            print(f"[{finding['severity'].upper()}] {finding['reason']}: {finding['statement']}")
    thresholds={**severities, 'none': 4}
    return 2 if any(severities[f['severity']] >= thresholds[args.fail_on] for f in findings) else 0
if __name__=='__main__':raise SystemExit(main())
