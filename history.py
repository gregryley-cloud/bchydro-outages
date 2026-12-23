"""Aggregate the public outage feed; no outage IDs or coordinates are archived."""
def outage_type(o):
    cause = str(o.get('cause') or '').strip().lower()
    if cause.startswith('planned work') or cause == 'planned outage':
        return 'planned'
    if cause and cause not in ('unknown', 'not available'):
        return 'unplanned'
    return 'unknown'

def summarize(rows):
    if not isinstance(rows, list):
        raise ValueError('Expected a list of outages')
    groups = {'province': {'BC': [0]*8}, 'region': {}, 'city': {}, 'restored': None}
    for o in rows:
        if not isinstance(o, dict) or 'numCustomersOut' not in o:
            raise ValueError('Invalid outage record')
        n = int(o['numCustomersOut'])
        if n < 0:
            raise ValueError('Negative customer count')
        region = str(o.get('regionName') or o.get('region') or 'Unknown region')
        city = str(o.get('municipality') or 'Unknown municipality')
        for level, key in [('province', 'BC'), ('region', region), ('city', city)]:
            v = groups[level].setdefault(key, [0]*8)
            v[0] += n
            v[1] += 1
            i = {'planned': 2, 'unplanned': 4, 'unknown': 6}[outage_type(o)]
            v[i] += n
            v[i+1] += 1
    return groups
