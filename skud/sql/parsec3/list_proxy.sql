SELECT i.[CODE] as Card16
      ,P.[LAST_NAME] as FirstName
      ,P.[FIRST_NAME] as SecondName
      ,P.[MIDDLE_NAME] as ThirdName
  FROM [Parsec3].[dbo].[IDENTIFIER] i
	   left join [Parsec3].[dbo].[PERSON] p on p.[PERS_ID] = i.[PERS_ID]
 WHERE i.[VALID_TO] is NULL or i.[VALID_TO] < CURRENT_TIMESTAMP
ORDER BY FirstName ASC