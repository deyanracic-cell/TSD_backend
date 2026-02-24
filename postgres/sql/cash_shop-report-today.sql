DO $$
DECLARE	cntall integer;
DECLARE amountall bigint;
BEGIN
	SELECT sum(ep.amount), count(ep.id)
      FROM public.erpi_purchase ep
     where ep.operday = CURRENT_DATE
      INTO amountall, cntall;


    CREATE TEMP TABLE tmp_table ON COMMIT DROP AS
    WITH RECURSIVE R as(
        SELECT ec.amount as amount, ec.id as id_articul, ec.id_purchase as id_purchase,
               gr.code as grcode, gr.name as grname, gr.parent_code as grparentcode, ep.operday as currdate
          FROM public.erpi_purchase ep
               join public.erpi_positions ec
                    join public.un_cg_product w
                         join public.un_cg_group gr on gr.code = w.group_code
                      on w.markingofthegood = ec.goodscode
                  on ec.id_purchase=ep.id
         where ep.operday = CURRENT_DATE
         UNION
        select r.amount as amount, r.id_articul as id_articul, r.id_purchase as id_purchase,
               gr.code as grcode, gr.name as grname, gr.parent_code as grparentcode, r.currdate as currdate
          from r
               join public.un_cg_group gr on gr.code = r.grparentcode
    )
    SELECT r.grcode as segmentcode, r.grname as segmentname,
           sum(R.amount) as amount, count(R.id_articul) as cntarticul, count(distinct R.id_purchase) as cntpurchase,
      	   ROUND( 100.00 * sum(R.amount) / amountall, 2) as amountper,
       	   ROUND( 100.00 * count(distinct R.id_purchase) / cntall, 2) as cntper,
       	   localtimestamp(0) as currentdate
      from R
     where R.grparentcode is NULL
     group by r.grcode, r.grname;
END $$;

SELECT * FROM tmp_table;