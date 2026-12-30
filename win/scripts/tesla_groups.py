"""车机库补丁数据（Tesla INFOZ 2026.26.200.11）。

偏移逐条移植自上游公开仓库：
  vent        ZZctines/tesla-infoz-vent-intro
  theater     ZZctines/tesla-infoz-theater-video
  drivemodes  ZZctines/tesla-infoz-drive-modes-tlssc
  otahide     ZZctines/tesla-infoz-ota-hide
  summon      ZZctines/tesla-infoz-smart-summon-utils
  fsd         ZZctines/tesla-infoz-fsd-control

六组共用 /var/car-menu/libGUI.patch 等副本，偏移互不重叠：每次下发的都是
「绝对目标字节」，启用/回退只改本组的几处，互不影响。
每处带 old（原版字节）：下发前在副本上核对，不符即中止（固件变了就是不符）。
"""

FILES = {
    "CG": {"path": "/usr/tesla/UI/lib/libQtCarGUI.so.1.0.0",
           "copy": "/var/car-menu/libGUI.patch", "svc": "qtcar"},
    "CV": {"path": "/usr/tesla/UI/lib/libQtCarVAPI.so.1.0.0",
           "copy": "/var/car-menu/libVAPI.patch", "svc": "qtcar-vehicle"},
    "CU": {"path": "/usr/tesla/UI/lib/libQtCarUtils.so.1.0.0",
           "copy": "/var/car-menu/libUtils.patch", "svc": "qtcar-vehicle"},
}

XPIN = "/sys/kernel/security/xpin/enforce"

GROUPS = [
    {
        "id": 'vent',
        "title": '副驾出风关闭 / 车辆欢迎动画',
        "desc": '把 VehicleUtils::supportsVentShutoff() / supportsVehicleIntro() 改成恒 true，中国区也能关副驾出风、上车播欢迎动画。',
        "patches": [
            {"sub": 'supportsVentShutoff 恒 true（副驾出风关闭）', "var": 'CG', "off": 63942000, "old": 'e9ab8360fe', "sym": '_ZN12VehicleUtils19supportsVentShutoffEv', "new": 'b001c39090'},
            {"sub": 'supportsVehicleIntro 恒 true（欢迎动画）', "var": 'CG', "off": 63839056, "old": '55534883', "sym": '_ZN12VehicleUtils20supportsVehicleIntroEv', "new": 'b001c390'},
        ],
    },
    {
        "id": 'theater',
        "title": '剧场 / 全档位视频 / 剧场全屏 / 个性喇叭',
        "desc": '放开剧场可点与全档位视频播放、挡内剧场全屏按钮、Boombox 个性喇叭的挡位/通话限制。',
        "patches": [
            {"sub": '剧场可点 + 全档播放', "var": 'CG', "off": 47288112, "old": '415455534883ec2064488b2c2528', "sym": '_ZN14TheaterManager14theaterAllowedEi', "new": 'b001c39090909090909090909090'},
            {"sub": '剧场可点 + 全档播放', "var": 'CG', "off": 53530928, "sym": '_ZN12VideoManager28allowVideoPlaybackInAllGearsEv', "old": '4156534883ec', "new": 'b801000000c3'},
            {"sub": '剧场挡内全屏（左上角全屏/还原按钮）', "var": 'CG', "off": 63853440, "old": '4156534883ec', "sym": '_ZN12VehicleUtils27fullscreenAppsInGearAllowedEv', "new": 'b001c3909090'},
            {"sub": '个性喇叭 Boombox（9 处：5 立即数 / 2 恒 0 / 1 跳转 / 1 换调用）', "var": 'CG', "off": 48202226, "old": 'e879e655ff', "new": 'b801000000'},
            {"sub": '个性喇叭 Boombox（9 处：5 立即数 / 2 恒 0 / 1 跳转 / 1 换调用）', "var": 'CG', "off": 48202363, "old": 'e8f0e555ff', "new": 'b801000000'},
            {"sub": '个性喇叭 Boombox（9 处：5 立即数 / 2 恒 0 / 1 跳转 / 1 换调用）', "var": 'CG', "off": 48202385, "old": 'e8dae555ff', "new": 'b801000000'},
            {"sub": '个性喇叭 Boombox（9 处：5 立即数 / 2 恒 0 / 1 跳转 / 1 换调用）', "var": 'CG', "off": 48202661, "old": 'e8c6e455ff', "new": 'b801000000'},
            {"sub": '个性喇叭 Boombox（9 处：5 立即数 / 2 恒 0 / 1 跳转 / 1 换调用）', "var": 'CG', "off": 48203656, "old": 'e8e3e055ff', "new": 'b801000000'},
            {"sub": '个性喇叭 Boombox（9 处：5 立即数 / 2 恒 0 / 1 跳转 / 1 换调用）', "var": 'CG', "off": 48057770, "old": 'e8a11a58ff', "new": '31c0909090'},
            {"sub": '个性喇叭 Boombox（9 处：5 立即数 / 2 恒 0 / 1 跳转 / 1 换调用）', "var": 'CG', "off": 48058333, "old": 'e86e1858ff', "new": '31c0909090'},
            {"sub": '个性喇叭 Boombox（9 处：5 立即数 / 2 恒 0 / 1 跳转 / 1 换调用）', "var": 'CG', "off": 48058341, "old": '7504', "new": 'eb59'},
            {"sub": '个性喇叭 Boombox（9 处：5 立即数 / 2 恒 0 / 1 跳转 / 1 换调用）', "var": 'CG', "off": 48203909, "old": 'e8e6f155ff', "new": 'e8c6f155ff'},
        ],
    },
    {
        "id": 'drivemodes',
        "title": '加速模式 / 牵引力控制 / TLSSC / 自动换挡 / AP 限速 / USS 十区',
        "desc": '加速模式多一档、牵引力控制滑块恒显示、TLSSC 红绿灯（GUI+VAPI）、自动换挡、AP 速度限制、USS 十区显示。',
        "patches": [
            {"sub": '加速模式多档位（4 处）', "var": 'CG', "off": 66735133, "old": '0f85bd000000', "new": '909090909090'},
            {"sub": '加速模式多档位（4 处）', "var": 'CG', "off": 66735205, "old": 'e866303bfe', "new": 'e9e9020000'},
            {"sub": '加速模式多档位（4 处）', "var": 'CG', "off": 66641082, "old": 'be03000000', "new": 'be02000000'},
            {"sub": '加速模式多档位（4 处）', "var": 'CG', "off": 66641136, "old": '400fb6f68d4602c3', "new": 'b8020000009090c3'},
            {"sub": '牵引力控制滑块恒显示（2 处）', "var": 'CG', "off": 68907263, "old": 'e89c1b1afe', "new": 'b801000000'},
            {"sub": '牵引力控制滑块恒显示（2 处）', "var": 'CG', "off": 68910466, "old": 'e8190f1afe', "new": 'b801000000'},
            {"sub": 'TLSSC · GUI 侧（5 处，含国家位图加 CN）', "var": 'CG', "off": 63998624, "old": '55534883ec28', "new": 'b001c3909090'},
            {"sub": 'TLSSC · GUI 侧（5 处，含国家位图加 CN）', "var": 'CG', "off": 63998800, "old": '415455534883ec20', "new": 'b001c39090909090'},
            {"sub": 'TLSSC · GUI 侧（5 处，含国家位图加 CN）', "var": 'CG', "off": 63998976, "old": '4883ec08', "new": 'b001c390'},
            {"sub": 'TLSSC · GUI 侧（5 处，含国家位图加 CN）', "var": 'CG', "off": 63866224, "old": '55534883ec28', "new": 'b001c3909090'},
            {"sub": 'TLSSC · GUI 侧（5 处，含国家位图加 CN）', "var": 'CG', "off": 64092203, "old": '48', "new": '68'},
            {"sub": 'TLSSC · VAPI 侧（5 处）', "var": 'CV', "off": 7697056, "old": '55534883ec28', "new": 'b001c3909090'},
            {"sub": 'TLSSC · VAPI 侧（5 处）', "var": 'CV', "off": 7697232, "old": '415455534883ec20', "new": 'b001c39090909090'},
            {"sub": 'TLSSC · VAPI 侧（5 处）', "var": 'CV', "off": 7697408, "old": '4883ec08', "new": 'b001c390'},
            {"sub": 'TLSSC · VAPI 侧（5 处）', "var": 'CV', "off": 7564656, "old": '55534883ec28', "new": 'b001c3909090'},
            {"sub": 'TLSSC · VAPI 侧（5 处）', "var": 'CV', "off": 7666624, "old": '4883ec08', "new": 'b001c390'},
            {"sub": '自动换挡 · GUI 侧（2 处）', "var": 'CG', "off": 63861024, "old": '4883ec08', "new": 'b001c390'},
            {"sub": '自动换挡 · GUI 侧（2 处）', "var": 'CG', "off": 63861072, "old": '55534883', "new": 'b001c390'},
            {"sub": '自动换挡 · VAPI 侧（2 处）', "var": 'CV', "off": 7559456, "old": '4883ec08', "new": 'b001c390'},
            {"sub": '自动换挡 · VAPI 侧（2 处）', "var": 'CV', "off": 7559504, "old": '55534883', "new": 'b001c390'},
            {"sub": 'AP 速度限制（2 处）', "var": 'CV', "off": 7900101, "old": '83e07f', "new": '83c880'},
            {"sub": 'AP 速度限制（2 处）', "var": 'CV', "off": 7932238, "old": '83e001', "new": '31c090'},
            {"sub": 'USS 十区 · VAPI 侧（2 处）', "var": 'CV', "off": 10066855, "old": '0f85e3000000', "new": '909090909090'},
            {"sub": 'USS 十区 · VAPI 侧（2 处）', "var": 'CV', "off": 10068915, "old": '01f33e00', "new": '091e3f00'},
        ],
    },
    {
        "id": 'otahide',
        "title": '关闭 OTA / 屏蔽更新弹窗与图标',
        "desc": 'canUpdate 恒返回 0（挡住倒计时与 gostaged），并屏蔽更新弹窗与状态栏更新图标。',
        "patches": [
            {"sub": 'SoftwareInstallPopup::canUpdate 恒 0（唯一门控点）', "var": 'CG', "off": 40052272, "old": '41564155', "sym": '_ZN20SoftwareInstallPopup9canUpdateEv', "new": '31c0c390'},
            {"sub": '屏蔽更新弹窗与状态栏图标（3 处）', "var": 'CG', "off": 40704503, "old": '0f95c2', "new": '31d290'},
            {"sub": '屏蔽更新弹窗与状态栏图标（3 处）', "var": 'CG', "off": 55252345, "old": '400f9fc6', "new": '31f69090'},
            {"sub": '屏蔽更新弹窗与状态栏图标（3 处）', "var": 'CG', "off": 44677392, "old": '41554154', "new": 'c3909090'},
        ],
    },
    {
        "id": 'summon',
        "title": '智能召唤距离限值 1000m / 配置变化不自动重启',
        "desc": 'readDasSmartSummonMessage 把 Travel/Proximity 限值固定 1000.0f；配置变化触发器恒真，改配置不再重启 QtCar 进程。',
        "patches": [
            {"sub": '智能召唤限值 1000m（2 处 float 写 1000.0f）', "var": 'CG', "off": 47460321, "old": 'c5f857c06685c90f85b2010000c5fa114318', "new": 'c7431800007a449090909090909090909090'},
            {"sub": '智能召唤限值 1000m（2 处 float 写 1000.0f）', "var": 'CG', "off": 47460353, "old": 'c5f857c06685c90f8582010000c5fa11431c', "new": 'c7431c00007a449090909090909090909090'},
            {"sub": '配置变化不自动重启 · libQtCarUtils', "var": 'CU', "off": 4706215, "old": 'e8a474e3ff', "new": 'b801000000'},
        ],
    },

    {
        "id": 'fsd',
        "title": 'FSD 控制权 / FSD 全能力放开',
        "desc": 'VehicleUtils / DasUtils 共 12 个 FSD 相关判定恒 true（GUI + VAPI 各 12 处，'
                '共 24 处）：FSD 控制权、批准区域、FSD 应用、允许 FSD 控制、允许自动启用 FSD、'
                '驻车启动 FSD、FSD 面板启动、驻车启动偏好、FSD 目的地行为、DAS 驻车启动、'
                'DAS 全自动驾驶、DAS 全自动驾驶启用。',
        "patches": [
            {"sub": 'VehicleUtils::hasFSDControl 恒 true（FSD 控制权）', "var": 'CG', "off": 63995552, "old": '4157415641', "sym": '_ZN12VehicleUtils13hasFSDControlEv', "new": 'b001c39090'},
            {"sub": 'VehicleUtils::hasFSDControl 恒 true（FSD 控制权）', "var": 'CV', "off": 7693984, "old": '4157415641', "sym": '_ZN12VehicleUtils13hasFSDControlEv', "new": 'b001c39090'},
            {"sub": 'VehicleUtils::isCarLocalizedToFsdApprovedRegion 恒 true（FSD 批准区域）', "var": 'CG', "off": 63981584, "old": '4155415455', "sym": '_ZN12VehicleUtils33isCarLocalizedToFsdApprovedRegionEv', "new": 'b001c39090'},
            {"sub": 'VehicleUtils::isCarLocalizedToFsdApprovedRegion 恒 true（FSD 批准区域）', "var": 'CV', "off": 7680016, "old": '4155415455', "sym": '_ZN12VehicleUtils33isCarLocalizedToFsdApprovedRegionEv', "new": 'b001c39090'},
            {"sub": 'VehicleUtils::hasFsdApp 恒 true（FSD 应用）', "var": 'CG', "off": 63857824, "old": '4154555348', "sym": '_ZN12VehicleUtils9hasFsdAppEv', "new": 'b001c39090'},
            {"sub": 'VehicleUtils::hasFsdApp 恒 true（FSD 应用）', "var": 'CV', "off": 7556256, "old": '4154555348', "sym": '_ZN12VehicleUtils9hasFsdAppEv', "new": 'b001c39090'},
            {"sub": 'VehicleUtils::allowFSDControl 恒 true（允许 FSD 控制）', "var": 'CG', "off": 64005184, "old": '4883ec08e8', "sym": '_ZN12VehicleUtils15allowFSDControlEv', "new": 'b001c39090'},
            {"sub": 'VehicleUtils::allowFSDControl 恒 true（允许 FSD 控制）', "var": 'CV', "off": 7703616, "old": '4883ec08e8', "sym": '_ZN12VehicleUtils15allowFSDControlEv', "new": 'b001c39090'},
            {"sub": 'VehicleUtils::allowAutoEnableFsd 恒 true（允许自动启用 FSD）', "var": 'CG', "off": 63860672, "old": '4154555348', "sym": '_ZN12VehicleUtils18allowAutoEnableFsdEv', "new": 'b001c39090'},
            {"sub": 'VehicleUtils::allowAutoEnableFsd 恒 true（允许自动启用 FSD）', "var": 'CV', "off": 7559104, "old": '4154555348', "sym": '_ZN12VehicleUtils18allowAutoEnableFsdEv', "new": 'b001c39090'},
            {"sub": 'VehicleUtils::hasStartFsdFromPark 恒 true（驻车启动 FSD）', "var": 'CG', "off": 64004080, "old": '4154555348', "sym": '_ZN12VehicleUtils19hasStartFsdFromParkEv', "new": 'b001c39090'},
            {"sub": 'VehicleUtils::hasStartFsdFromPark 恒 true（驻车启动 FSD）', "var": 'CV', "off": 7702512, "old": '4154555348', "sym": '_ZN12VehicleUtils19hasStartFsdFromParkEv', "new": 'b001c39090'},
            {"sub": 'VehicleUtils::startFsdFromFsdPanelEnabled 恒 true（FSD 面板启动）', "var": 'CG', "off": 64004512, "old": '4154555348', "sym": '_ZN12VehicleUtils27startFsdFromFsdPanelEnabledEv', "new": 'b001c39090'},
            {"sub": 'VehicleUtils::startFsdFromFsdPanelEnabled 恒 true（FSD 面板启动）', "var": 'CV', "off": 7702944, "old": '4154555348', "sym": '_ZN12VehicleUtils27startFsdFromFsdPanelEnabledEv', "new": 'b001c39090'},
            {"sub": 'VehicleUtils::enableStartFsdFromParkPreference 恒 true（驻车启动偏好）', "var": 'CG', "off": 64004352, "old": '4156534883', "sym": '_ZN12VehicleUtils32enableStartFsdFromParkPreferenceEv', "new": 'b001c39090'},
            {"sub": 'VehicleUtils::enableStartFsdFromParkPreference 恒 true（驻车启动偏好）', "var": 'CV', "off": 7702784, "old": '4156534883', "sym": '_ZN12VehicleUtils32enableStartFsdFromParkPreferenceEv', "new": 'b001c39090'},
            {"sub": 'VehicleUtils::hasFsdDestinationBehavior 恒 true（FSD 目的地行为）', "var": 'CG', "off": 64004672, "old": '4155415455', "sym": '_ZN12VehicleUtils25hasFsdDestinationBehaviorEv', "new": 'b001c39090'},
            {"sub": 'VehicleUtils::hasFsdDestinationBehavior 恒 true（FSD 目的地行为）', "var": 'CV', "off": 7703104, "old": '4155415455', "sym": '_ZN12VehicleUtils25hasFsdDestinationBehaviorEv', "new": 'b001c39090'},
            {"sub": 'DasUtils::startFsdFromParkEnabled 恒 true（DAS 驻车启动）', "var": 'CG', "off": 47042240, "old": '4155415455', "sym": '_ZN8DasUtils23startFsdFromParkEnabledEv', "new": 'b001c39090'},
            {"sub": 'DasUtils::startFsdFromParkEnabled 恒 true（DAS 驻车启动）', "var": 'CV', "off": 7968896, "old": '4155415455', "sym": '_ZN8DasUtils23startFsdFromParkEnabledEv', "new": 'b001c39090'},
            {"sub": 'DasUtils::hasFullSelfDriving 恒 true（DAS 全自动驾驶）', "var": 'CG', "off": 47040880, "old": '55534883ec', "sym": '_ZN8DasUtils18hasFullSelfDrivingEv', "new": 'b001c39090'},
            {"sub": 'DasUtils::hasFullSelfDriving 恒 true（DAS 全自动驾驶）', "var": 'CV', "off": 7967536, "old": '55534883ec', "sym": '_ZN8DasUtils18hasFullSelfDrivingEv', "new": 'b001c39090'},
            {"sub": 'DasUtils::fullSelfDrivingEnabled 恒 true（DAS 全自动驾驶启用）', "var": 'CG', "off": 47041008, "old": '55534883ec', "sym": '_ZN8DasUtils22fullSelfDrivingEnabledEv', "new": 'b001c39090'},
            {"sub": 'DasUtils::fullSelfDrivingEnabled 恒 true（DAS 全自动驾驶启用）', "var": 'CV', "off": 7967664, "old": '55534883ec', "sym": '_ZN8DasUtils22fullSelfDrivingEnabledEv', "new": 'b001c39090'},
        ],
    },
]

BY_ID = {g["id"]: g for g in GROUPS}

