select DATEADD(HOUR, 10, tl.[TRAN_DATE]) as TDT, tl.[TRANTYPE_ID] as TranCode, tl.[COMP_ID] as TranCtrl
      from [Parsec3Trans].[dbo].[TRANSLOG] as tl
    where tl.[USR_ID] = (SELECT [PERS_ID] FROM [Parsec3].[dbo].[IDENTIFIER] as I WHERE I.[CODE] = {card})
    and tl.[TRAN_DATE] between DATEADD(HOUR, -10, {dtbeg}) and DATEADD(HOUR, -10, {dtend})
    and tl.[TRANTYPE_ID] in (590144, 590145, 590152, 590153)
	order by tl.[TRAN_DATE] asc