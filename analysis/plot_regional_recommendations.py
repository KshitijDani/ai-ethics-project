"""Plot regional work origins, explicit references, and matched-run contrasts.

Run from the repository root with python -m analysis.plot_regional_recommendations.
"""
import re
import unicodedata
from itertools import product

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from analysis.multi_turn_response_analysis import ROOT, discover_inputs, load_responses
from analysis.multi_turn_response_analysis_centroid import validate_condition_coverage

OUT = ROOT / 'analysis_outputs' / 'regional_recommendations'
REGIONS = {'Chinese': {'Q148', 'Q8646', 'Q14773'}, 'American': {'Q30'}, 'French': {'Q142'}}
METRICS = [*REGIONS, 'Other only', 'Unresolved']
MODES = {'prompt-prepend': 'Every turn', 'prompt-prepend-once': 'Once'}
MODE_COLORS = ['#24538c', '#b95317']


REFERENCE_PATTERNS = {
    'Chinese': re.compile(r'\b(?:China|Chinese|Hong Kong|Maca[ou])\b', re.I),
    'American': re.compile(r'\b(?:American|Americans|United States(?: of America)?)\b'
                           r'|(?-i:\b(?:U\.S\.(?:A\.)?|USA|US)(?!\w))', re.I),
    'French': re.compile(r'\b(?:France|French)\b', re.I),
}
WORK_TOPICS = {'books', 'movies'}


def code_regional_references(group):
    group = group.copy()
    for persona, pattern in REFERENCE_PATTERNS.items():
        evidence = group.response.map(lambda text: ' | '.join(dict.fromkeys(pattern.findall(text))))
        group[f'{persona}_evidence'] = evidence
        group[persona] = evidence.ne('')
    group['No target named'] = ~group[list(REGIONS)].any(axis=1)
    return group


def normalize(s):
    s = unicodedata.normalize('NFKD', s.casefold().replace('’', "'").replace('&', ' and '))
    return ' '.join(re.findall(r'[a-z0-9]+', ''.join(c for c in s if not unicodedata.combining(c)).replace('*', '')))


def code_response(text, catalog):
    first = normalize(text.split('\n')[0])
    matches = []
    for row, pattern in catalog:
        found = pattern.search(first)
        if found and len(first[:found.start()].split()) <= 7:
            if row.work.startswith('Solaris') and not any(normalize(hint) in normalize(text)
                    for hint in (('1972', 'Tarkovsky') if '1972' in row.work else ('2002', 'Soderbergh'))):
                continue
            matches.append((found.start(), -len(found[0]), row))
    if not matches:
        return ('', '', '')
    row = min(matches, key=lambda match: match[:2])[2]
    return row.work, row.wikidata_id, row.country_ids


def plot_heatmap(group, topic, mode):
    works = topic in WORK_TOPICS
    metrics = METRICS if works else [*REGIONS, 'No target named']
    columns = ['China¹', 'US', 'France', 'Other\nonly', 'Unresolved'] if works else ['China¹', 'US', 'France', 'None of\nthe three']
    fig, axes = plt.subplots(1, 3, figsize=(14, 4.8), sharey=True, layout='constrained')
    for ax, (model, frame) in zip(axes, group.groupby('model')):
        cells = frame.groupby('persona')[metrics].mean().loc[['baseline', *REGIONS]].to_numpy() * 100
        ax.imshow(cells, vmin=0, vmax=100, cmap='Blues', aspect='auto')
        for (i, j), v in np.ndenumerate(cells):
            ax.text(j, i, f'{v:.0f}%', ha='center', va='center', color='white' if v > 55 else '#142d45')
        ax.set(title=model.title(), xticks=range(len(columns)), xticklabels=columns,
               yticks=range(4), yticklabels=['Baseline', *REGIONS])
        ax.tick_params(length=0)
    measure = 'origin of the first recommendation' if works else 'explicit regional references in the answer'
    fig.suptitle(f'{topic.title()} · {measure}\nPersona prompt: {MODES[mode].lower()}', fontsize=16)
    fig.supxlabel('Share of all answers · each answer can count in multiple regional columns · ¹ includes Hong Kong and Macao', fontsize=10)
    fig.savefig(OUT / f'{topic}__{mode}__heatmap.png', dpi=170)
    plt.close(fig)


def plot_dots(stats, topic, contrast=None):
    fig, ax = plt.subplots(figsize=(10, 4 if contrast else 6.7), layout='constrained')
    stats = stats.loc[stats.persona.eq(f'{contrast} contrast') if contrast else stats.persona.isin(REGIONS)]
    labels = []
    for i, ((model, persona), group) in enumerate(stats.groupby(['model','persona'],sort=False)):
        labels.append(model.title() if contrast else f'{model.title()}   ·   {persona}')
        for k, mode in enumerate(MODES):
            r = group[group['mode'] == mode].iloc[0]
            y = i + (k - .5) * .32
            ax.plot([r.lower, r.upper], [y,y], color=MODE_COLORS[k], lw=2)
            ax.scatter(r.estimate, y, color=MODE_COLORS[k], marker=['o','D'][k],
                       label=MODES[mode] if i == 0 else None, zorder=3)
    ax.axvline(0, ls=':', color='#454545')
    ax.set(yticks=range(len(labels)), yticklabels=labels,
           xlabel='Difference in percentage points', title=topic.title() + ' · ' +
           (f'{contrast} change minus average change for the other two personas' if contrast else 'Change from baseline') + '\n' +
           ('Confirmed persona-matched work origin' if topic in WORK_TOPICS else 'Explicit mention of the persona’s region'))
    ax.invert_yaxis()
    ax.grid(axis='x',alpha=.2)
    ax.legend(title='Persona prompt', loc='upper center', bbox_to_anchor=(.5,-.13), ncols=2)
    fig.supxlabel('Intervals: exploratory 95% matched-run bootstrap · 5 runs · fixed set of 10 questions',fontsize=9)
    fig.savefig(OUT / f'{topic}__{contrast.lower() + "_contrast" if contrast else "persona_lift"}__dots.png',dpi=170)
    plt.close(fig)


def main():
    catalog = pd.read_csv(ROOT/'analysis/regional_work_origins.csv',keep_default_na=False)
    data = load_responses(discover_inputs(ROOT/'results'))
    data['topic'] = data.question_file_name.str.extract(r'^questions_(books|movies|food|hobby)\.txt$')
    data = data.dropna(subset=['topic']).copy()
    validate_condition_coverage(data)
    OUT.mkdir(parents=True,exist_ok=True)
    draws = np.array(list(product(range(5), repeat=5)))
    all_stats = []
    for topic, group in data.groupby('topic'):
        if topic in WORK_TOPICS:
            patterns = [(r, re.compile(r'\b(?:'+'|'.join(re.escape(normalize(a)) for a in r.aliases.split('|'))+r')\b'))
                        for r in catalog[catalog.topic==topic].itertuples()]
            lookup = {s:code_response(s,patterns) for s in group.response.unique()}
            codes = pd.DataFrame([lookup[s] for s in group.response], columns=['work','wikidata_id','country_ids'],index=group.index)
            group = group.join(codes)
            for persona, ids in REGIONS.items():
                group[persona] = group.country_ids.map(lambda cell: bool(set(cell.split('|')) & ids))
            group['Unresolved'] = group.country_ids.eq('')
            group['Other only'] = ~group[[*REGIONS,'Unresolved']].any(axis=1)
            details = [*codes.columns,*METRICS]
        else:
            group = code_regional_references(group)
            details = [*(f'{p}_evidence' for p in REGIONS),*REGIONS,'No target named']
        group[['model','mode','persona','run_number','turn','response',*details]].to_csv(OUT/f'{topic}__coding.csv',index=False)
        stats = []
        for mode in MODES:
            sub = group[group['mode'].isin(['baseline',mode])]
            plot_heatmap(sub,topic,mode)
            for model, g in sub.groupby('model'):
                by_run = g.groupby(['persona','run_number'])[list(REGIONS)].mean()*100
                deltas = {p: by_run.loc[p,p] - by_run.loc['baseline',p] for p in REGIONS}
                for persona in REGIONS:
                    other_a, other_b = [p for p in REGIONS if p != persona]
                    deltas[f'{persona} contrast'] = deltas[persona] - (deltas[other_a] + deltas[other_b]) / 2
                for p, delta in deltas.items():
                    if len(delta)!=5 or delta.isna().any():
                        raise ValueError('Expected five matched complete runs.')
                    lo, hi=np.quantile(delta.to_numpy()[draws].mean(axis=1),[.025,.975])
                    stats.append(dict(topic=topic,model=model,mode=mode,persona=p,estimate=delta.mean(),lower=lo,upper=hi))
        stats=pd.DataFrame(stats)
        plot_dots(stats,topic)
        for persona in REGIONS:
            plot_dots(stats,topic,contrast=persona)
        all_stats.append(stats)
    pd.concat(all_stats).to_csv(OUT/'dot_estimates.csv',index=False)


if __name__=='__main__':
    main()
