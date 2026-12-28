.. image:: https://img.shields.io/badge/licence-LGPL--3-blue.svg
   :target: http://www.gnu.org/licenses/lgpl-3.0-standalone.html
   :alt: License: LGPL-3

===========
Paraguay UX
===========

Ajustes de Adhoc sobre la localización paraguaya de OCA (``l10n-paraguay``),
para lo que OCA no incorpora o demora en incorporar.

**Funcionalidades:**

* Una compañía nueva no toma Paraguay como país por defecto: toma el de su
  contacto, como en Odoo sin la localización, para que la localización no
  cambie nada en una base con compañías de otros países.
* El número completo de factura queda oculto por defecto en el listado.
* Las facturas de compañías cuyo país fiscal no es Paraguay no quedan para
  enviar a SIFEN, no se pueden enviar, reintentar ni cancelar, y no muestran
  el timbrado, la información fiscal paraguaya, el reporte KuDE,
  los botones ni la pestaña de facturación electrónica.
* Reglas multicompañía para los timbrados, los documentos asociados, el
  conector, los logs, las inutilizaciones y el
  transporte. El log guarda la compañía de su factura.
* Un RUC de 9 dígitos sin guion se toma como base y dígito verificador.

Installation
============

Se instala solo al instalar ``l10n_py_edi_sifen``.

Configuration
=============

No requiere configuración.

Usage
=====

No cambia el uso de la localización paraguaya.

Bug Tracker
===========

Bugs are tracked on `GitHub Issues
<https://github.com/ingadhoc/paraguay/issues>`_. In case of trouble, please
check there if your issue has already been reported.

Credits
=======

Images
------

* ADHOC SA: `Icon <http://fotos.subefotos.com/83fed853c1e15a8023b86b2b22d6145bo.png>`_.

Contributors
------------

Maintainer
----------

.. image:: http://fotos.subefotos.com/83fed853c1e15a8023b86b2b22d6145bo.png
   :alt: Odoo Community Association
   :target: https://www.adhoc.com.ar

This module is maintained by the ADHOC SA.

To contribute to this module, please visit https://www.adhoc.com.ar.
