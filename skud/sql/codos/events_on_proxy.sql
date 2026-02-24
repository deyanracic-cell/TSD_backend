SELECT
  N as EventId,
  NUM_KD as LogCard,
  DT as TimeEntry,
  EV_N as EventCode,
  EV_TEXT as EventName,
  POBJ_TEXT as ZoneName,
  POBJ_N as ZoneCode
FROM [dbo].[LOGTAB]
WHERE NUM_KD IS NOT NULL
  AND DT BETWEEN {start_date} AND {end_date}
  AND EV_N in (7, 8, 9, 10)
  AND NUM_KD IN ({cards})