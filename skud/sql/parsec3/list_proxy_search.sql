  SELECT
			i.[CODE] as Card16,
      P.[LAST_NAME] as LastName,
      P.[FIRST_NAME] as FirstName,
      P.[MIDDLE_NAME] as ThirdName
  FROM [Parsec3].[dbo].[IDENTIFIER] i
	   left join [Parsec3].[dbo].[PERSON] p on p.[PERS_ID] = i.[PERS_ID]
  WHERE ((LAST_NAME LIKE {Last_name}) OR (I.CODE LIKE {card}))
  ORDER BY FirstName ASC