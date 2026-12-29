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
* El dígito verificador del cliente se recalcula siempre que cambia el RUC,
  también al importar.
* Correcciones del documento que se envía a SIFEN, hasta que OCA las incorpore:
  precio con IVA y descuento de cada ítem, cantidad en la unidad del producto,
  totales de IVA, "Pago inmediato" como contado, código y nombre de los
  departamentos y ciudades, nombre del tipo de transacción, de la moneda y del
  país, fecha y hora de la firma, y firma sin prefijo.
* Las ciudades se buscan por nombre en el catálogo de SIFEN (``data/sifen_cities.csv``).
  Si no está la de la compañía, no se envía; si no está la del cliente, no se informa
  su dirección: SIFEN la exige completa, con número, departamento y ciudad.
* La descripción de la actividad económica de la compañía tiene que ser igual a la
  que SIFEN tiene para ese código.
* El KuDE de una factura en otra moneda se genera con el reporte de Odoo: la
  librería ``pykude`` escribe todos los importes en guaraníes y sin decimales.
* Antes de enviar se controla que la factura esté publicada y que tenga actividad
  económica, tipo de cambio y unidad de medida válidos.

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
