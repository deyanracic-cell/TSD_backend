SELECT DISTINCT
      [NUM_KD] as Proxy,
      [F_NAME] as FirstName,
      [S_NAME] as SecondName,
      [M_NAME] as ThirdName
FROM [dbo].[CLITAB]
  where [F_NAME] like '%гост%'
ORDER BY FirstName ASC