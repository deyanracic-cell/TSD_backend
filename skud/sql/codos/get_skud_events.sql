SELECT
  CL.F_NAME as FirstName,
  CL.S_NAME as LastName,
  L.N as EventId,
  L.NUM_KD as LogCard,
  L.DT as TimeEntry,
  L.EV_N as EventCode,
  L.EV_TEXT as EventName,
  L.POBJ_TEXT as ZoneName,
  L.POBJ_N as ZoneCode
FROM [dbo].[LOGTAB] as L
JOIN [dbo].[CLITAB] as CL
  ON L.CLI_N = CL.N
WHERE  ((L.NUM_KD LIKE {card}) OR (CL.F_NAME LIKE {family}))
  AND EV_N in (7, 8, 9, 10)
  AND DT BETWEEN {date_from} AND {date_to}
ORDER BY TimeEntry