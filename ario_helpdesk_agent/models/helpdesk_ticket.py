import requests
import logging
from odoo import models, fields, api, _

_logger = logging.getLogger(__name__)

class HelpdeskTicket(models.Model):
    _inherit = 'helpdesk.ticket'

    def action_ario_dispatch_webhook(self):

        for ticket in self:
            if ticket.team_id.name != 'Ario':
                continue

            config = self.env['ir.config_parameter'].sudo()
            service_url = config.get_param('ario.webhook.url')
            auth_token = config.get_param('ario.webhook.token')

            if not service_url:
                _logger.warning("Ario Webhook: URL is not set in System Parameters.")
                continue

            available_teams = self.env['helpdesk.team'].search([('name', '!=', 'Ario')]).mapped('name')

            payload = {
                "ticket_id": ticket.id,
                "ticket_title": ticket.name or "",
                "ticket_description": ticket.description or "",
                "user_name": ticket.partner_id.name or "Unknown",
                "available_teams": available_teams
            }

            headers = {
                "Content-Type": "application/json",
                "Authorization": f"Bearer {auth_token}"
            }

            try:
                _logger.info(f"Sending ticket {ticket.id} to external AI service...")
                response = requests.post(service_url, json=payload, headers=headers, timeout=10)

                if response.status_code == 200:
                    result = response.json()
                    suggested_team = result.get('suggested_team')
                    reason = result.get('reason', 'AI Logic')

                    if suggested_team:
                        target_team = self.env['helpdesk.team'].search([('name', '=', suggested_team)], limit=1)

                        if target_team:
                            old_team = ticket.team_id.name
                            ticket.write({'team_id': target_team.id})

                            msg = f"🔄 **AI Dispatcher**: Moved to **{target_team.name}**.<br/>Reason: {reason}"
                            ticket.message_post(body=msg)
                        else:
                            ticket.message_post(
                                body=f"⚠️ AI suggested '{suggested_team}', but this team does not exist in Odoo.")
                    else:
                        ticket.message_post(body="⚠️ External service did not return a valid team name.")
                else:
                    _logger.error(f"External Service Error: {response.status_code} - {response.text}")
                    ticket.message_post(body=f"⚠️ AI Service Connection Failed (Status: {response.status_code})")

            except Exception as e:
                _logger.error(f"Ario Webhook Error: {e}")
                ticket.message_post(body=f"⚠️ Internal Error calling AI Service: {str(e)}")
