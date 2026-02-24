SELECT i.[CODE] as Proxy,
			 P.[LAST_NAME] as FirstName,
			 P.[FIRST_NAME] as SecondName,
			 P.[MIDDLE_NAME] as ThirdName
  FROM [Parsec3].[dbo].[IDENTIFIER] i
	   left join [Parsec3].[dbo].[PERSON] p on p.[PERS_ID] = i.[PERS_ID]
  WHERE last_name like '%гост%' and last_name like {num}
ORDER BY FirstName ASC