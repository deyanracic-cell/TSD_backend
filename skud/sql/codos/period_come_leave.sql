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
      FROM [dbo].[CLITAB] as P
     WHERE P.[NUM_KD] = @cardNumber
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
         values(7,3,'COME')
         insert into #tmpEvents
         values(8,3,'LEAVE')

        set @eventCode = NULL
        SELECT @dtbefore = TL.[DT], @eventCode = T.[eventCode]
          FROM [dbo].[LOGTAB] as TL
               LEFT	JOIN #tmpEvents t ON t.[EV_N] = TL.[EV_N] and t.[POBJ_N] = TL.[POBJ_N]
         WHERE TL.[CLI_N] = @userId
           AND TL.[DT] = (SELECT max(TLM.[DT])
                                      FROM [dbo].[LOGTAB] as TLM
                                           LEFT	JOIN #tmpEvents tm
                                             ON tm.[EV_N] = TLM.[EV_N] and tm.[POBJ_N] = TLM.[POBJ_N]
                                     WHERE TLM.[CLI_N] = @userId
                                       AND TLM.[DT] between dateadd(day, -1, @dtbeg) and @dtbeg
                                       and tm.[eventCode] in ('COME', 'LEAVE'))

        if (@eventCode is NULL or @eventCode != 'COME')
            SELECT @dtmin = MIN(TL.[DT])
              FROM [dbo].[LOGTAB] as TL
                   LEFT	JOIN #tmpEvents t ON t.[EV_N] = TL.[EV_N] and t.[POBJ_N] = TL.[POBJ_N]
             WHERE TL.[CLI_N] = @userId
               AND TL.[DT] between @dtbeg and @dtend
               and t.[eventCode] = 'COME'
        else
            set @dtmin = @dtbefore

        set @eventCode = NULL
        SELECT @dtafter = TL.[DT], @eventCode = T.[eventCode]
          FROM [dbo].[LOGTAB] as TL
               LEFT	JOIN #tmpEvents t ON t.[EV_N] = TL.[EV_N] and t.[POBJ_N] = TL.[POBJ_N]
         WHERE TL.[CLI_N] = @userId
           AND TL.[DT] = (SELECT min(TLM.[DT])
                                      FROM [dbo].[LOGTAB] as TLM
                                           LEFT	JOIN #tmpEvents tm
                                             ON tm.[EV_N] = TLM.[EV_N] and tm.[POBJ_N] = TLM.[POBJ_N]
                                     WHERE TLM.[CLI_N] = @userId
                                       AND TLM.[DT] between @dtend and dateadd(day, 1, @dtend)
                                       and tm.[eventCode] in ('COME', 'LEAVE'))

        if (@eventCode is NULL or @eventCode != 'LEAVE')
            SELECT @dtmax = MAX(TL.[DT])
              FROM [dbo].[LOGTAB] as TL
                   LEFT	JOIN #tmpEvents t ON t.[EV_N] = TL.[EV_N] and t.[POBJ_N] = TL.[POBJ_N]
             WHERE TL.[CLI_N] = @userId
               AND TL.[DT] between @dtbeg and @dtend
               and t.[eventCode] = 'LEAVE'
        else
            set @dtmax = @dtafter

    end

    SELECT P.[NUM_KD],
           TLF.[EV_N] as FTranCode,
           TLF.[POBJ_N] as FTranCtrlID,
           TLF.[DT] as FTDT,
           TLL.[EV_N] as LTranCode,
           TLL.[POBJ_N] as LTranCtrlID,
           TLL.[DT] as LTDT
      from [dbo].[CLITAB] as P
           LEFT JOIN [dbo].[LOGTAB] as TLF
				LEFT JOIN #tmpEvents tf ON tf.[EV_N] = TLF.[EV_N] and tf.[POBJ_N] = TLF.[POBJ_N]
             on TLF.[CLI_N] = P.[N] and TLF.[DT] = @dtmin
           LEFT JOIN [dbo].[LOGTAB] as TLL
				LEFT JOIN #tmpEvents tl ON tl.[EV_N] = TLL.[EV_N] and tl.[POBJ_N] = TLL.[POBJ_N]
             on TLL.[CLI_N] = P.[N] and TLL.[DT] = @dtmax
     WHERE P.[N] = @userId
       and tf.[eventCode] = 'COME'
       and tl.[eventCode] = 'LEAVE'

    drop table #tmpEvents
    SET NOCOUNT OFF