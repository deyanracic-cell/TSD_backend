SELECT
  I.[CODE] as LogCard,
	TL.TRANTYPE_ID as EventCode,
	TD.TRANTYPE_DESC as EventName,
	TL.COMP_ID as ZoneCode,
	TL.TRAN_DATE as TimeEntry,
	COMP.COMP_NAME as ZoneName
FROM [Parsec3].[dbo].[IDENTIFIER] as I
LEFT JOIN [Parsec3Trans].[dbo].[TRANSLOG] as TL ON TL.USR_ID = I.PERS_ID
LEFT JOIN [Parsec3].[dbo].[COMPONENT] as COMP
  ON COMP.COMP_ID = TL.COMP_ID
LEFT JOIN [Parsec3].[dbo].[TRANTYPES_DESC] as TD
  ON TD.TRANTYPE_ID = TL.TRANTYPE_ID
WHERE TL.TRAN_DATE IS NOT NULL
  AND TL.TRAN_DATE BETWEEN convert(datetime2, {start_date}) AND convert(datetime2, {end_date})
  AND TL.TRANTYPE_ID IN (590152, 590153, 590144, 590145)
  AND I.CODE IN ({cards})
  AND LOCALE = 'RU'
ORDER BY TimeEntry