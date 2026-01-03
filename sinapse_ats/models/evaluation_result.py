from odoo import models, fields, api


class AiResumeEvaluationResult(models.Model):
    _name = 'ai.resume.evaluation.result'
    _description = 'AI Resume Evaluation Result'
    _order = 'score desc'

    parent_id = fields.Many2one(
        'ai.resume.evaluation',
        string='Evaluation Name',
        ondelete='cascade',
        required=True
    )
    applicant_id = fields.Many2one(
        'hr.applicant',
        string='Applicant',
        required=True
    )

    score = fields.Float(
        string='Score (0 to 100)',
        help='Score calculated by the AI model'
    )

    status = fields.Selection([
        ('pending', 'Pending'),
        ('accepted', 'Accepted'),
        ('rejected', 'Rejected'),
    ], string='Status', default='pending', compute='_compute_status', store=True)

    ai_feedback = fields.Text(string='AI Analysis')

    @api.depends('score')
    def _compute_status(self):
        for rec in self:
            threshold = 0
            if rec.parent_id and rec.parent_id.acceptance_threshold:
                threshold = rec.parent_id.acceptance_threshold

            if rec.score >= threshold:
                rec.status = 'accepted'
            else:
                rec.status = 'rejected'
