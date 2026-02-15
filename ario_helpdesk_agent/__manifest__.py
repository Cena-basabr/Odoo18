{
    'name': 'Ario AI Helpdesk Agent',
    'version': '1.0',
    'summary': 'AI Agent to dispatch tickets from Ario team to other teams',
    'description': """
        این ماژول یک تیم به نام Ario ایجاد می‌کند.
        تیکت‌های ایجاد شده در این تیم توسط هوش مصنوعی تحلیل شده 
        و بر اساس محتوا به تیم فنی، فروش یا ... منتقل می‌شوند.
    """,
    "icon": "/ario_helpdesk_agent/static/description/Untitled.png",

    'category': 'Services/Helpdesk',
    'author': 'Your Name',
    'depends': ['helpdesk', 'base_automation'],
    'data': [
        'data/helpdesk_team_data.xml',
        'data/server_action_data.xml',
    ],
    'installable': True,
    'application': False,
    'license': 'LGPL-3',
}
