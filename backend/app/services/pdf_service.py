import math
import os
import re
from io import BytesIO
from datetime import datetime
from typing import List, Dict
from fpdf import FPDF

FONT_CANDIDATES = [
    'DejaVuSans.ttf',
    'Arial.ttf',
    'Calibri.ttf',
    'Tahoma.ttf',
    'LiberationSans-Regular.ttf'
]


def _find_unicode_font() -> str | None:
    local_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'fonts'))
    for name in FONT_CANDIDATES:
        candidate = os.path.join(local_dir, name)
        if os.path.exists(candidate):
            return candidate

    windir = os.environ.get('WINDIR', r'C:\Windows')
    for name in FONT_CANDIDATES:
        candidate = os.path.join(windir, 'Fonts', name)
        if os.path.exists(candidate):
            return candidate

    unix_paths = ['/usr/share/fonts/truetype', '/usr/share/fonts', '/usr/local/share/fonts', '/Library/Fonts']
    for root in unix_paths:
        for name in FONT_CANDIDATES:
            candidate = os.path.join(root, name)
            if os.path.exists(candidate):
                return candidate
    return None


def _register_font(pdf: FPDF) -> str:
    font_path = _find_unicode_font()
    if font_path:
        try:
            pdf.add_font('SACFont', '', font_path, uni=True)
            pdf.add_font('SACFont', 'B', font_path, uni=True)
            pdf.add_font('SACFont', 'I', font_path, uni=True)
            pdf.add_font('SACFont', 'BI', font_path, uni=True)
            return 'SACFont'
        except Exception:
            pass
    return 'Helvetica'


def _set_pdf_font(pdf: FPDF, font_family: str, style: str, size: int):
    try:
        pdf.set_font(font_family, style, size)
    except Exception:
        fallback = 'Helvetica'
        try:
            pdf.set_font(fallback, style, size)
        except Exception:
            pdf.set_font(fallback, '', size)


def _normalize_list(field):
    if isinstance(field, list):
        return [str(item).strip() for item in field if str(item).strip()]
    if isinstance(field, str):
        return [line.strip(' -\t*') for line in field.splitlines() if line.strip()]
    return []


def _report_producer_id_for_pdf(producer_id: str) -> str:
    if not producer_id:
        return 'N/A'
    normalized = str(producer_id).strip()
    match = re.match(r'^p-(\d+)$', normalized, re.I)
    if match:
        return f"USER-{int(match.group(1)):03d}"
    match = re.match(r'^user-(\d+)$', normalized, re.I)
    if match:
        return f"USER-{int(match.group(1)):03d}"
    return normalized


def _write_section(pdf: FPDF, title: str, text: str, font_family: str) -> None:
    _set_pdf_font(pdf, font_family, 'B', 13)
    pdf.cell(0, 8, title, ln=True)
    pdf.ln(1)
    _set_pdf_font(pdf, font_family, '', 11)
    pdf.multi_cell(0, 6, text)
    pdf.ln(3)


def create_summary_pdf(summary: Dict, issues: List = None) -> bytes:
    pdf = FPDF(format='letter')
    pdf.set_auto_page_break(auto=True, margin=15)
    font_family = _register_font(pdf)
    pdf.add_page()
    _set_pdf_font(pdf, font_family, 'B', 16)
    pdf.cell(0, 10, 'Rapport SAC - Synthèse', ln=True)
    pdf.ln(4)

    _set_pdf_font(pdf, font_family, '', 12)
    pdf.cell(0, 8, f"Total feedbacks: {summary.get('total_feedback', 0)}", ln=True)
    pdf.ln(4)

    if issues:
        _set_pdf_font(pdf, font_family, 'B', 12)
        pdf.cell(0, 8, 'Top problèmes critiques :', ln=True)
        pdf.ln(2)
        _set_pdf_font(pdf, font_family, '', 11)
        for issue in issues[:10]:
            if isinstance(issue, dict):
                label = issue.get('categorie_probleme') or issue.get('_id') or 'Inconnu'
                count = issue.get('count', 0)
            else:
                label, count = issue
            pdf.multi_cell(0, 6, f'- {label} : {count}')
    pdf.ln(6)
    return pdf.output(dest='S').encode('latin-1', 'replace')


def create_feedback_report_pdf(feedback: dict, report: dict) -> bytes:
    pdf = FPDF(format='letter')
    pdf.set_auto_page_break(auto=True, margin=15)
    font_family = _register_font(pdf)
    pdf.add_page()

    _set_pdf_font(pdf, font_family, 'B', 18)
    pdf.cell(0, 10, 'SAC - Rapport de feedback producteur', ln=True)
    pdf.ln(4)

    def _format_header_value(value, default='N/A') -> str:
        if value is None:
            return default
        if isinstance(value, float) and math.isnan(value):
            return default
        value_str = str(value).strip()
        return value_str if value_str else default

    severity_text = _format_header_value(report.get('priorite') or report.get('severite'))
    cause_probable = report.get('cause_probable')
    if isinstance(cause_probable, dict):
        cause_lines = []
        base_fb = cause_probable.get('base_feedback')
        if base_fb:
            cause_lines.append(f"Retour direct : {base_fb}")
        for hypothesis in cause_probable.get('hypotheses', []):
            cause_lines.append(f"Hypothèse : {hypothesis}")
        niveau = cause_probable.get('niveau_certitude')
        if niveau:
            cause_lines.append(f"Niveau de certitude : {niveau}")
        cause_probable = ' | '.join(cause_lines)
    else:
        cause_probable = str(cause_probable or 'N/A')

    producer_label = feedback.get('producer_id') or feedback.get('user_code') or feedback.get('created_by') or feedback.get('user_id') or feedback.get('id') or 'N/A'
    header_items = [
        ('Producteur', _report_producer_id_for_pdf(producer_label)),
        ('Région', feedback.get('region') or 'N/A'),
        ('Campagne', feedback.get('campagne') or feedback.get('campaign') or 'N/A'),
        ('Note qualité', str(feedback.get('note_qualite') or 'N/A')),
        ('Sévérité', severity_text.capitalize()),
        ('Cause probable', cause_probable),
    ]
    for label, value in header_items:
        _set_pdf_font(pdf, font_family, 'B', 11)
        pdf.cell(40, 7, f'{label}:', ln=False)
        _set_pdf_font(pdf, font_family, '', 11)
        pdf.multi_cell(0, 7, value)
    pdf.ln(2)

    feedback_text = str(feedback.get('text') or feedback.get('feedback_brut') or '').strip() or 'Aucun texte de feedback fourni.'
    _write_section(pdf, 'Feedback brut complet du producteur', feedback_text, font_family)

    resume = str(report.get('resume_executif') or '').strip() or 'Résumé exécutif non disponible.'
    _write_section(pdf, 'Résumé exécutif', resume, font_family)

    analysis_field = report.get('analyse_detaillee') or report.get('analyse_feedbacks')
    if isinstance(analysis_field, list):
        analysis_text = ' '.join([str(item).strip() for item in analysis_field])
    else:
        analysis_text = str(analysis_field or 'Analyse détaillée non disponible.')
    _write_section(pdf, 'Analyse détaillée', analysis_text, font_family)

    points = _normalize_list(report.get('points_critiques'))
    if not points:
        points = ['Points critiques non disponibles']
    _set_pdf_font(pdf, font_family, 'B', 13)
    pdf.cell(0, 8, 'Points critiques identifiés', ln=True)
    pdf.ln(1)
    _set_pdf_font(pdf, font_family, '', 11)
    for point in points:
        pdf.multi_cell(0, 6, f'- {point}')
    pdf.ln(3)

    recos = _normalize_list(report.get('recommandations'))
    if not recos:
        recos = ['Recommandations non disponibles']
    _set_pdf_font(pdf, font_family, 'B', 13)
    pdf.cell(0, 8, 'Recommandations', ln=True)
    pdf.ln(1)
    _set_pdf_font(pdf, font_family, '', 11)
    for idx, rec in enumerate(recos, start=1):
        pdf.multi_cell(0, 6, f'{idx}. {rec}')
    pdf.ln(3)

    actions = report.get('actions_immediates') or report.get('actions') or []
    normalized_actions = []
    for action in actions:
        if isinstance(action, dict):
            normalized_actions.append(f"{action.get('delai', 'N/A')}: {action.get('action', '')}")
        else:
            normalized_actions.append(str(action))
    actions = _normalize_list(normalized_actions)
    if not actions:
        actions = ['Actions immédiates non disponibles']
    _set_pdf_font(pdf, font_family, 'B', 13)
    pdf.cell(0, 8, 'Actions immédiates', ln=True)
    pdf.ln(1)
    _set_pdf_font(pdf, font_family, '', 11)
    for idx, action in enumerate(actions, start=1):
        pdf.multi_cell(0, 6, f'{idx}. {action}')
    pdf.ln(3)

    indicateurs = _normalize_list(report.get('indicateurs_succes'))
    if indicateurs:
        _set_pdf_font(pdf, font_family, 'B', 13)
        pdf.cell(0, 8, 'Indicateurs de succès', ln=True)
        pdf.ln(1)
        _set_pdf_font(pdf, font_family, '', 11)
        for idx, indicator in enumerate(indicateurs, start=1):
            pdf.multi_cell(0, 6, f'{idx}. {indicator}')
        pdf.ln(3)

    benchmarks = _normalize_list(report.get('benchmarks_comparaison'))
    if benchmarks:
        _set_pdf_font(pdf, font_family, 'B', 13)
        pdf.cell(0, 8, 'Benchmarks comparatifs', ln=True)
        pdf.ln(1)
        _set_pdf_font(pdf, font_family, '', 11)
        for idx, benchmark in enumerate(benchmarks, start=1):
            pdf.multi_cell(0, 6, f'{idx}. {benchmark}')
        pdf.ln(3)

    conclusion = str(report.get('conclusion_finale') or '').strip()
    if conclusion:
        _write_section(pdf, 'Conclusion finale', conclusion, font_family)

    # Section de sources supprimée volontairement : le rapport repose désormais sur Mistral et n'affiche plus de liens de source.
    # Footer de génération supprimé car inutile pour le rapport final.

    return pdf.output(dest='S').encode('latin-1', 'replace')
