DO $$
DECLARE             warescode varchar(7);
DECLARE price bigint;
DECLARE amount bigint;
BEGIN
                warescode := lpad('{warescode}', 7, '0');

    SELECT sum(ec.count) as amount
      FROM public.erpi_purchase ep
           LEFT join public.erpi_positions ec on ec.id_purchase=ep.id
     where ep.operday = CURRENT_DATE
       and ec.goodscode = warescode
      into amount;

    select pr.price as price
      from public.un_cg_price pr
     where pr.product_marking = warescode and current_date between pr.begindate and pr.enddate
      into price;

    CREATE TEMP TABLE tmp_table ON COMMIT DROP AS
    select amount as amount, price as price;
END $$;

SELECT * FROM tmp_table;
