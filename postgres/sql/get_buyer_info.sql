DO $$
DECLARE waresbarcode varchar(13);
BEGIN
        waresbarcode := '{waresbarcode}';

    CREATE TEMP TABLE tmp_table ON COMMIT DROP AS
    with wc as (
        select pr.productcode as warescode, cast(substring(waresbarcode from char_length(sb.element)+ 1 for 5) as bigint) as waresamount, sb.element as barcode
          from scales_productentity_barcodes sb
               left join scales_productentity pr on pr.id = sb.scales_productentity_id
         where waresbarcode like (sb.element||'%')
         union distinct
        select b.product_marking as warescode, b.count as waresamount, b.code as barcode
          from un_cg_barcode b
         where (LENGTH(waresbarcode) > 7 and b.code=waresbarcode) or (LENGTH(waresbarcode) <= 7 and b.product_marking=RIGHT('0000000{waresbarcode}', 7))
    )
                select wc.warescode as warescode, wc.barcode, w.fullname as waresname, w.measure_code, w.vat,
                   pr.price / 100.00 as price, wc.waresamount, pr.price / 100.00 * wc.waresamount /  1000.00  as waressumma, waresbarcode as waresbarcode,
                   current_timestamp as ctm, pr.begindate, pr.enddate, localtimestamp as ltm
      from wc
                  left join un_cg_product w on w.markingofthegood = wc.warescode
           left join un_cg_price pr on pr.product_marking = wc.warescode and (current_timestamp + interval '{timezone} hours') between pr.begindate and pr.enddate and pr.department_number=1 and pr.price_number=1
      order by pr.begindate desc
      limit 1;
END $$;

SELECT * FROM tmp_table;

