{
    "name": "Paraguay UX",
    "author": "ADHOC SA",
    "website": "www.adhoc.com.ar",
    "category": "Localization",
    "license": "LGPL-3",
    "version": "18.0.1.1.0",
    "depends": [
        "l10n_py_edi_sifen",
    ],
    "data": [
        "security/l10n_py_ux_security.xml",
        "views/account_move_views.xml",
        "views/sifen_fixes_views.xml",
    ],
    "installable": True,
    "auto_install": ["l10n_py_edi_sifen"],
}
