SELECT
  PL.LAST_NAME as LastName,
  PL.FIRST_NAME as FirstName,
  I.[CODE] as LogCard,
	TL.TRANTYPE_ID as EventCode,
	TD.TRANTYPE_DESC as EventName,
	TL.COMP_ID as ZoneCode,
	TL.TRAN_DATE as TimeEntry,
	COMP.COMP_NAME as ZoneName
FROM [Parsec3].[dbo].[IDENTIFIER] as I
LEFT JOIN [Parsec3Trans].[dbo].[TRANSLOG] as TL
  ON TL.USR_ID = I.PERS_ID
LEFT JOIN [Parsec3].[dbo].[COMPONENT] as COMP
  ON COMP.COMP_ID = TL.COMP_ID
LEFT JOIN [Parsec3].[dbo].[TRANTYPES_DESC] as TD
  ON TD.TRANTYPE_ID = TL.TRANTYPE_ID AND LOCALE = 'RU'
LEFT JOIN [Parsec3].[dbo].[PERSON] as PL
	ON I.PERS_ID = PL.PERS_ID
WHERE ((I.CODE LIKE ({card})) OR (PL.LAST_NAME LIKE {family}))
    AND TL.TRANTYPE_ID IS NOT NULL
    AND TL.TRAN_DATE BETWEEN convert(datetime2, {date_from}) AND convert(datetime2, {date_to})
    AND TL.TRANTYPE_ID IN (590152, 590153, 590144, 590145)
ORDER BY TimeEntry