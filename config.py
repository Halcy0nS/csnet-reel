def config(file, group, folder, steamid, codec):
    seq = []
    for k, r in enumerate(sorted(group, key=lambda a: a["t"]), 1):
        cam = dict(tick=r["start"], playerSteamId=steamid, playerName="")
        seq.append(
            dict(
                number=k,
                startTick=r["start"],
                endTick=r["end"],
                showXRay=False,
                showAssists=True,
                showOnlyDeathNotices=False,
                playersOptions=[],
                playerCameras=[cam],
                cameras=[],
                playerVoicesEnabled=False,
                recordAudio=True,
                deathNoticesDuration=4,
            )
        )

    cfg = dict(
        demoPath=file,
        recordingSystem="HLAE",
        recordingOutput="video",
        encoderSoftware="FFmpeg",
        width=1920,
        height=1080,
        framerate=60,
        trueView=False,
        closeGameAfterRecording=True,
        concatenateSequences=False,
        outputFolderPath=str(folder),
        outputFileName="take",
        sequences=seq,
        ffmpegSettings=dict(
            customLocationEnabled=False,
            customExecutableLocation="",
            audioBitrate=192,
            constantRateFactor=17,
            videoContainer="mp4",
            videoCodec=codec,
            audioCodec="aac",
            inputParameters="",
            outputParameters="-quality quality -rc cqp -qp_i 17 -qp_p 19"
            if codec == "h264_amf"
            else "",
        ),
    )
    return cfg
