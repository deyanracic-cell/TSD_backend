SELECT sum(ep.amount), count(ep.id)
      FROM public.erpi_purchase ep
     where ep.operday = CURRENT_DATE