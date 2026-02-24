SELECT D.[ID_DOOR] as num, D.[AreaName] as name
  FROM [dbo].[Doors] as D
WHERE D.[Deleted] is NULL
