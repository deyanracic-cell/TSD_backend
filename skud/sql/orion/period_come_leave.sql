 SET NOCOUNT ON
    declare @cardNumber nvarchar(8)
    declare @dtbeg datetime
    declare @dtend datetime
    declare @dtmin datetime
    declare @dtmax datetime


    --set @cardNumber = '008C00EE'
    --set @dtbeg = '2016-12-22T20:00:00'
    --set @dtend = '2016-12-23T08:00:00'

    set @cardNumber = {card}
    set @dtbeg = {dtbeg}
    set @dtend = {dtend}
    declare @userId int

    SELECT @userId = P.[N]
      FROM [dbo].[pList] as P
     WHERE P.[ID] = @cardNumber
--       AND P.[Deleted] is NULL

    create table #tmpEvents(
        EV_N smallint,
        POBJ_N int,
        eventCode nvarchar(15)
    )

    if (@userId is not null)
    begin
        declare @dtbefore datetime
        declare @dtafter datetime
        declare @eventCode nvarchar(15)

        --:inserts:
         insert into #tmpEvents
         values(1,'COME')
         insert into #tmpEvents
         values(2,'LEAVE')

        set @eventCode = NULL
        SELECT @dtbefore = TL.[DT], @eventCode = T.[eventCode]
          FROM [dbo].[pLogData] as TL
               LEFT JOIN [dbo].[AccessZone] az ON az.ID = TL.DoorIndex
               LEFT	JOIN #tmpEvents t ON t.[EV_N] = TL.[Mode] and t.[POBJ_N] = az.[GIndex]
         WHERE TL.[HozOrgan] = @userId
           AND TL.[TimeVal] = (SELECT max(TLM.[DT])
                                      FROM [dbo].[pLogData] as TLM
                                           LEFT JOIN [dbo].[AccessZone] az ON azm.ID = TLM.DoorIndex
                                           LEFT	JOIN #tmpEvents tm
                                             ON tm.[HozOrgan] = TLM.[HozOrgan] and tm.[POBJ_N] = azm.[GIndex]
                                     WHERE TLM.[HozOrgan] = @userId
                                       AND TLM.[TimeVal] between dateadd(day, -1, @dtbeg) and @dtbeg
                                       and tm.[eventCode] in ('COME', 'LEAVE'))

        if (@eventCode is NULL or @eventCode != 'COME')
            SELECT @dtmin = MIN(TL.[TimeVal])
              FROM [dbo].[pLogData] as TL
                   LEFT	JOIN #tmpEvents t ON t.[EV_N] = TL.[HozOrgan] and t.[GIndex] = TL.[GIndex]
             WHERE TL.[HozOrgan] = @userId
               AND TL.[TimeVal] between @dtbeg and @dtend
               and t.[eventCode] = 'COME'
        else
            set @dtmin = @dtbefore

        set @eventCode = NULL
        SELECT @dtafter = TL.[TimeVal], @eventCode = T.[eventCode]
          FROM [dbo].[pLogData] as TL
               LEFT	JOIN #tmpEvents t ON t.[EV_N] = TL.[HozOrgan] and t.[POBJ_N] = TL.[GIndex]
         WHERE TL.[HozOrgan] = @userId
           AND TL.[TimeVal] = (SELECT min(TLM.[DT])
                                      FROM [dbo].[pLogData] as TLM
                                           LEFT	JOIN #tmpEvents tm
                                             ON tm.[EV_N] = TLM.[HozOrgan] and tm.[POBJ_N] = TLM.[GIndex]
                                     WHERE TLM.[HozOrgan] = @userId
                                       AND TLM.[TimeVal] between @dtend and dateadd(day, 1, @dtend)
                                       and tm.[eventCode] in ('COME', 'LEAVE'))

        if (@eventCode is NULL or @eventCode != 'LEAVE')
            SELECT @dtmax = MAX(TL.[TimeVal])
              FROM [dbo].[pLogData] as TL
                   LEFT	JOIN #tmpEvents t ON t.[EV_N] = TL.[HozOrgan] and t.[POBJ_N] = TL.[GIndex]
             WHERE TL.[HozOrgan] = @userId
               AND TL.[TimeVal] between @dtbeg and @dtend
               and t.[eventCode] = 'LEAVE'
        else
            set @dtmax = @dtafter

    end

    SELECT P.[HozOrgan],
           TLF.[Mode] as FTranCode,
           TLF.[GIndex] as FTranCtrlID,
           TLF.[TimeVal] as FTDT,
           TLL.[Mode] as LTranCode,
           TLL.[GIndex] as LTranCtrlID,
           TLL.[TimeVal] as LTDT
      from [dbo].[pList] as P
           LEFT JOIN [dbo].[pLogData] as TLF
				LEFT JOIN #tmpEvents tf ON tf.[EV_N] = TLF.[Mode] and tf.[POBJ_N] = TLF.[GIndex]
             on TLF.[HozOrgan] = P.[HozOrgan] and TLF.[TimeVal] = @dtmin
           LEFT JOIN [dbo].[pLogData] as TLL
				LEFT JOIN #tmpEvents tl ON tl.[EV_N] = TLL.[Mode] and tl.[POBJ_N] = TLL.[GIndex]
             on TLL.[HozOrgan] = P.[HozOrgan] and TLL.[TimeVal] = @dtmax
     WHERE P.[N] = @userId
       and tf.[eventCode] = 'COME'
       and tl.[eventCode] = 'LEAVE'

    drop table #tmpEvents
    SET NOCOUNT OFF
