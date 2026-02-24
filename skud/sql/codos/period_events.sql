select lt.[DTNOW] as TDT, lt.[EV_N] as TranCode, lt.[POBJ_N] as TranCtrl
  from [dbo].[LOGTAB] lt
 where lt.[NUM_KD] = {card}
   and lt.[DTNOW] between {dtbeg} and {dtend}
   and lt.[EV_N] in (7,8,9,10)
 order by lt.[DTNOW] asc