# ITS 映像分析 v3.4

試合動画にマークを付け、選んだ場面をMP4にまとめるブラウザアプリです。利用者側でPythonやFFmpegを導入する必要はありません。動画は端末内で処理します。

## 操作手順

1. ChromeまたはEdgeで公開ページを開きます。公開前の試用はダウンロードした index.html を直接開いて行えます。試用版と公開版の間でデータを移す場合は分析JSONを使います。
2. 動画を1本以上登録します。再開時は各区分の元動画を再選択します。画質・音声を指定し「全動画の出力テスト」を実行します。各動画の冒頭・中盤・終盤から原則2秒ずつをつないだ映像を確認して分析を開始します。
3. 「通し視聴」でボタンまたは数字キー1〜6からマークを記録します。「振り返り」で確認し、分類、場面、コメント、時刻を編集します。
4. 「動画出力」で場面と分類を選び、作成後に「完成MP4を保存」を押します。長い出力は3分・5分・10分の分割上限を選び、各MP4を順番に作成・保存します。
5. 保存に失敗したら「分析JSON保存」で退避します。未保存の編集も退避できます。別タブで変更があった場合は退避の後に再読み込みします。JSON復元は全試合を入れ替えるので、必要な場合は先に現行データを退避します。

出力中はタブを表示し、PCをスリープさせずに待ちます。非表示や長い描画停止を検知すると中止します。分割は同じページを開いている間、中止した番号から再試行できます。試合・動画・出力区間・分類の選択・設定が変わると分割計画を作り直します。

前回の完成動画は次の出力に失敗しても保存できます。完成済みと録画中のMP4データの合計を512 MiBで制限します。容量不足の場合は完成動画を保存してから「完成動画を解放」を押し、再試行します。20分の一括出力は480pを目安にし、720p以上では分割を選びます。

MP4の映像はH.264です。音声はAACを優先し、利用できないブラウザでは対応時にOpusを使用します。普段の再生アプリで保存した動画を開いて確認してください。「動画出力用JSON」は出力計画の予備で、分析データ退避には「分析JSON保存」を使用します。

## 開発者向けテスト

Node.js、Playwright、Chromeまたは対応するChromium、FFmpegとffprobeをテスト環境に用意します。利用者側のインストールは不要です。

    npm install --no-save playwright
    node unit-test.cjs
    node tests/audit.cjs
    ITS_EXTRA=1 node tests/audit.cjs
    ITS_V34=storage node tests/audit.cjs
    ITS_V34=split node tests/audit.cjs
    ITS_MATCH_PATH=/private/match.mp4 ITS_V34=preflight node tests/audit.cjs
    ITS_V34=damaged node tests/audit.cjs
    ITS_V34=layout node tests/audit.cjs
    ITS_V34=interruption node tests/audit.cjs
    ITS_V34=restore-race node tests/audit.cjs
    ITS_MATCH_PATH=/private/match.mp4 ITS_EXPORT_SECONDS=15 node tests/audit.cjs

- 実動画の出力尺には180、300、600、1200秒も指定できます。20分は ITS_QUALITY=480 を指定します。ITS_CLIP_START で切り出し開始位置を変更できます。
- 実動画を指定した状態で ITS_V34=split-long を使うと、720pで20分一括出力の容量ガードと、3分・15秒の実分割を検証します。
- ITS_BROWSER でブラウザ実行ファイル、ITS_CHANNEL で chrome や msedge、ITS_FILE=1 でHTMLを直接開く方式を指定できます。上の環境変数指定例はBash向けです。Windows PowerShellでは、例えば $env:ITS_CHANNEL='msedge' としてから node tests/audit.cjs を実行します。
- 試合動画、生成MP4、分析JSONを公開リポジトリに追加しないでください。

## GitHub Pagesへの反映

リポジトリ直下の index.html と README.md をパッケージの同名ファイルで更新します。unit-test.cjs と tests/audit.cjs は開発用です。報告書とテスト用映像はサイトの動作に必要ありません。
