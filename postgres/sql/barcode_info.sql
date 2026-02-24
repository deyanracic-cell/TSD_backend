select current_timestamp as ctm,
       localtimestamp as ltm,
       (select juristicpersonname from topology_juristic_person where is_default=true limit 1) as juristic_name, -- Юр. имя
       wc.warescode as warescode, -- Локальный код товара
       wc.barcode, -- ШК
       w.fullname as waresname, -- Наименование
       w.measure_code, -- Мерность
       w.vat, -- НДС в %
       country.name as country_name, -- Страна производитель
       coalesce(product_weight.precisionproduct, 0.001) * 1000 as ratio, -- Соотношение
       pr.price / 100.0 as price, -- Цена за (шт/кг)
       wc.amount * coalesce(product_weight.precisionproduct, 0.001) as waresamount, -- Количество
       round(cast(pr.price * wc.amount * coalesce(product_weight.precisionproduct, 0.001) as numeric), 0) / 100.0 as waressumma, -- Сумма
       pr.begindate, -- Дата начала действия цены
       pr.enddate, -- Дата окончания действия цены
       pr.department_number, -- Номер департамента
       wc.marked, -- Является ли товар маркированым
       pr.begindate, -- Начало действия цены
       pr.enddate, -- Конец действия цены
       coalesce(product_piece.markingofthegood is not null, false) as is_piece_product, -- Штучный товар
       coalesce(product_weight.markingofthegood is not null, false) as is_weight_product, -- Весовой товар
       coalesce(alko.alcoholic_content is not null, false) as is_alcohol, -- Алкоголь
       coalesce(tobacco.precisionproduct is not null, false) as is_tobacco -- Табак
from (
    select
        pr.productcode as warescode,
        cast(substring('{barcode}' from char_length(sb.element) + 1 for 5) as bigint) as amount,
        '{barcode}' as barcode,
        false as marked
    from scales_productentity_barcodes sb
    left join scales_productentity pr on pr.id = sb.scales_productentity_id
    where '{barcode}' like (sb.element||'%')
    union distinct
    select
        b.product_marking as warescode,
        b.count as amount,
        b.code as barcode,
        b.marked as marked
    from un_cg_barcode b
    where (LENGTH('{barcode}') > 7
        and b.code='{barcode}') or (LENGTH('{barcode}') <= 7 and b.product_marking='{fill_zero_barcode}')
) as wc
left join un_cg_product w on w.markingofthegood = wc.warescode
left join un_cg_price pr on pr.product_marking = wc.warescode
    and (current_timestamp) between cast(pr.begindate || '+{tz_offset}' as timestamptz) and cast(pr.enddate || '+{tz_offset}' as timestamptz) and  pr.price_number = 1 and pr.department_number = 1
left join un_cg_product_spirits alko on alko.markingofthegood = wc.warescode
left join un_cg_productciggy tobacco on tobacco.markingofthegood = wc.warescode
left join un_cg_product_weight product_weight on product_weight.markingofthegood = wc.warescode
left join un_cg_productpiece product_piece on product_piece.markingofthegood = wc.warescode
left join un_cg_country country on w.country_code = country.code
order by pr.department_number