import requests
import base64
import logging

from odoo import models, fields, api, _
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class AiResumeEvaluation(models.Model):
    _name = 'ai.resume.evaluation'
    _description = 'AI Resume Evaluation Settings'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(string='Evaluation Title', required=True, default='New Evaluation')

    job_id = fields.Many2one(
        'hr.job',
        string='Job Position',
        required=True,
        domain="[('active', '=', True)]",
        tracking=True,
    )

    applicant_ids = fields.Many2many(
        'hr.applicant',
        string='Received Resumes',
        readonly=False,
    )

    analysis_criteria = fields.Text(
        string='Evaluation Criteria (Prompt)',
        required=True,
        placeholder='Criteria the agent should check in the resume...'
    )

    weighted_skills = fields.Text(
        string='High-Weighted Skills',
        placeholder='Skills that carry more weight (e.g., Python, Linux...)'
    )

    acceptance_threshold = fields.Integer(
        string='Acceptance Threshold (%)',
        default=70,
        required=True
    )

    result_ids = fields.One2many(
        'ai.resume.evaluation.result',
        'parent_id',
        string='Final Results'
    )

    # Statistics and Status
    total_applicants = fields.Integer(
        string='Total Applicants',
        compute='_compute_stats',
        store=True
    )
    average_score = fields.Float(
        string='Average Score',
        compute='_compute_stats',
        digits=(2, 2),
        store=True
    )

    state = fields.Selection(
        [
            ('draft', 'Draft'),
            ('running', 'In Progress'),
            ('done', 'Done'),
            ('error', 'Error'),
        ],
        string='Status',
        default='draft',
        tracking=True
    )

    processed_count = fields.Integer(
        string='Processed Resumes',
        default=0
    )

    last_error_message = fields.Char(
        string='Last Error'
    )

    @api.depends('applicant_ids', 'result_ids.score')
    def _compute_stats(self):
        for rec in self:
            rec.total_applicants = len(rec.applicant_ids)
            results = rec.result_ids.filtered(lambda r: r.score > 0)
            if results:
                rec.average_score = sum(results.mapped('score')) / len(results)
            else:
                rec.average_score = 0.0

    @api.onchange('job_id')
    def _onchange_job_id(self):
        if self.job_id:
            applicants = self.env['hr.applicant'].search([
                ('job_id', '=', self.job_id.id)
            ])
            self.applicant_ids = applicants.ids
        else:
            self.applicant_ids = [(5, 0, 0)]

    def open_applicants(self):
        self.ensure_one()
        return {
            'name': 'Applicants List',
            'type': 'ir.actions.act_window',
            'res_model': 'hr.applicant',
            'view_mode': 'list,form',
            'domain': [('id', 'in', self.applicant_ids.ids)],
            'context': {'create': False},
        }

    def open_results(self):
        self.ensure_one()
        return {
            'name': 'Analysis Results',
            'type': 'ir.actions.act_window',
            'res_model': 'ai.resume.evaluation.result',
            'view_mode': 'list,form',
            'domain': [('parent_id', '=', self.id)],
            'context': {'create': False},
        }

    def action_run_ai_analysis(self):
        """
        Execute resume analysis
        """
        API_URL = "http://127.0.0.1:8000/api/evaluate"

        for rec in self:
            _logger.info(f"Starting analysis for {rec.display_name}. Applicants: {len(rec.applicant_ids)}")

            if not rec.applicant_ids:
                raise UserError(_("No resumes selected in the list."))

            if not rec.job_id.description:
                raise UserError(_("Job Description is missing for this position."))

            # Reset previous state
            rec.result_ids.unlink()
            rec.processed_count = 0
            rec.state = 'running'
            rec.last_error_message = False

            # Save initial state to DB
            self._cr.commit()

            processed_count = 0

            for applicant in rec.applicant_ids:
                # Safe name retrieval
                app_name = applicant.partner_name or applicant.display_name or "Unknown"

                # Strategy 1: Search in ir.attachment
                attachment = self.env['ir.attachment'].search([
                    ('res_model', '=', 'hr.applicant'),
                    ('res_id', '=', applicant.id),
                    ('mimetype', 'in',
                     ['application/pdf', 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
                      'text/plain'])
                ], limit=1, order='create_date desc')

                # Strategy 2: Search in Chatter messages
                if not attachment:
                    messages = self.env['mail.message'].search([
                        ('model', '=', 'hr.applicant'),
                        ('res_id', '=', applicant.id),
                        ('attachment_ids', '!=', False)
                    ], limit=3, order='date desc')

                    for msg in messages:
                        att = msg.attachment_ids.filtered(lambda a: a.mimetype in ['application/pdf',
                                                                                   'application/vnd.openxmlformats-officedocument.wordprocessingml.document'])
                        if att:
                            attachment = att[0]
                            break

                if not attachment:
                    _logger.warning(f"SKIPPING: Applicant {app_name} (ID: {applicant.id}) has NO valid resume file.")
                    continue

                _logger.info(f"PROCESSING: {app_name} with file {attachment.name}")

                try:
                    file_content = base64.b64decode(attachment.datas or b'')

                    files_payload = {
                        'resumes': (attachment.name, file_content, attachment.mimetype)
                    }
                    data_payload = {
                        'job_description': rec.job_id.description,
                        'hiring_criteria': rec.analysis_criteria,
                        'threshold': rec.acceptance_threshold,
                    }

                    response = requests.post(API_URL, files=files_payload, data=data_payload, timeout=120)
                    response.raise_for_status()

                    results_json = response.json()
                    res_data = results_json[0] if isinstance(results_json, list) else results_json

                    final_score = res_data.get('scores', {}).get('final', 0)
                    feedback = res_data.get('short_report', 'No Analysis')

                    if res_data.get('message'):
                        feedback = f"Error: {res_data.get('message')}"
                        final_score = 0

                    self.env['ai.resume.evaluation.result'].create({
                        'parent_id': rec.id,
                        'applicant_id': applicant.id,
                        'score': final_score,
                        'ai_feedback': feedback,
                    })

                    processed_count += 1
                    rec.processed_count = processed_count

                    # Important: Commit changes so user sees progress on refresh
                    self._cr.commit()

                except Exception as e:
                    _logger.error(f"Error processing {app_name}: {e}")
                    rec.last_error_message = str(e)
                    self._cr.commit()  # Save error state

            if processed_count == 0:
                if rec.last_error_message:
                    rec.state = 'error'
                else:
                    rec.last_error_message = "No resume files found for selected applicants."
                    rec.state = 'error'
            else:
                rec.state = 'done'

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Processing Complete'),
                'message': _('Analysis completed for %s resumes.') % processed_count,
                'type': 'success',
                'sticky': False,
            }
        }
