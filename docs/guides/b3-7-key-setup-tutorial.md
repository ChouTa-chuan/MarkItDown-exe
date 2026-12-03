# CPU 測試通道：建立簽署金鑰與 GitHub secret 的逐步教學

2026-12-03 撰寫，依據 [B3-7 設計](../development-records/runs/b3-7-cpu-channel-design-2026-11-24/README.md)（reviewer 已通過）。Windows 與 GitHub 畫面的按鈕名稱未在實機核對，畫面和文字對不上時，請截圖（遮住任何金鑰內容）回報，不要自己猜。

## 先知道這三件事

1. **這是什麼**：做一把「簽章用金鑰」。私鑰放在 GitHub 的受保護設定裡，只有 CI 簽署時才用；公鑰會寫進程式，讓 App 驗證簽章。
2. **做完之後的限制**：這一輪只讓 GitHub 的 Windows 主機驗證簽章流程。你自己的電腦要等 B3-12／13，而且你另行決定是否放寬「不對外上傳 CPU 元件」的限制後，才能實機離線安裝測試。
3. **私鑰絕對不能貼到任何地方**：不要貼到對話、Issue、PR、檔案或 CI 記錄。要回報時只給「公開金鑰」和「指紋」。

大約 20 分鐘。你需要：Windows 10 或 11 的電腦、GitHub 帳號（repo 擁有者）。

## 步驟 1：確認有 OpenSSH 用戶端

1. 按「開始」，搜尋 **Windows PowerShell**，打開。
2. 貼上下面這一行，按 Enter：

   ```powershell
   Get-Command ssh-keygen.exe
   ```

3. 看到一行有 `ssh-keygen.exe` 的路徑就可以往下做。
4. 如果顯示找不到：到 Windows「設定 → 選用功能 → 新增功能」，搜尋並安裝 **OpenSSH 用戶端**，裝完關掉 PowerShell 再開一次，重做步驟 1。如果沒有安裝權限，請管理者幫你裝，或換一台已裝好的電腦做完整段。

## 步驟 2：建立金鑰

請**只貼這一段**，貼完 Enter。

```powershell
$folder = Join-Path $env:LOCALAPPDATA 'MarkItDown-KeySetup'
$key = Join-Path $folder 'cpu-test-ed25519'
if ((Test-Path -LiteralPath $key) -or (Test-Path -LiteralPath "$key.pub")) { throw '已存在金鑰，請沿用既有檔案。' }
New-Item -ItemType Directory -Path $folder -Force | Out-Null
ssh-keygen.exe -t ed25519 -f "$key" -C "MarkItDown CPU test channel"
```

- 它會問兩次 passphrase（密碼）：**兩次都直接按 Enter，不要輸入任何東西**。這樣 CI 才能自動簽署。
- 資料夾請放在你自己的使用者目錄（上面預設就是），不要換到雲端同步或共用資料夾。
- 看到「Your identification has been saved」和一個 key fingerprint，就成功了。
- 如果顯示「已存在金鑰」：不要刪，先回報，不要自己重做。

## 步驟 3：顯示公開金鑰與指紋

**等步驟 2 完全跑完**，再另外貼這一段（這一段可以隨時重貼來重新顯示）：

```powershell
$publicKey = Join-Path $env:LOCALAPPDATA 'MarkItDown-KeySetup\cpu-test-ed25519.pub'
Get-Content -LiteralPath $publicKey -ErrorAction Stop
ssh-keygen.exe -E sha256 -lf $publicKey
```

畫面會有兩行：一行 `ssh-ed25519 AAAA…` 開頭（公開金鑰），一行 `SHA256:…`（指紋）。**這兩行可以公開**，請整段複製回報給我。**不要**去打開或複製沒有 `.pub` 的那個檔案。

## 步驟 4：在 GitHub 建立受保護的環境

1. 打開 repo 網頁，點 **Settings → Environments → New environment**。
2. 名稱輸入 `cpu-test-signing`，建立。
3. 在 **Deployment branches and tags** 選 **Selected branches and tags**。選了之後畫面會顯示「No branch or tag rules applied yet」，這時**所有分支仍可部署**，一定要再加規則：點 **Add deployment branch or tag rule**，**Ref type** 選 **Branch**，名稱欄**自己輸入** `main`（畫面不會預先列出），按 **Add rule**。完成後清單只能有 `main` 一筆。
4. 打開 **Required reviewers**，把**你自己的 GitHub 帳號**加進去，儲存。
5. 如果你有看到 **Prevent self-review** 選項：**不要勾**。勾了你就無法核准自己啟動的簽署流程。
6. 如果找不到 Required reviewers：先截圖回報（可能是 repo 方案或權限限制），不要跳過這一步。

## 步驟 5：把私鑰放進 GitHub secret（有複製貼上，最容易出錯）

**順序很重要：先複製，再開 GitHub 的視窗貼上。** GitHub 的視窗要名稱和值都有內容才能儲存，Value 空著按 Add secret 會出現「Name and value are required」。

1. 先到 Windows **設定 → 系統 → 剪貼簿**，把「剪貼簿歷程記錄」和「跨裝置同步」都**關閉**。
2. 到 PowerShell，貼這一段後按 Enter（它會把私鑰編碼後放進剪貼簿，畫面不會顯示內容）：

   ```powershell
   $key = Join-Path $env:LOCALAPPDATA 'MarkItDown-KeySetup\cpu-test-ed25519'
   Set-Clipboard -Value ([Convert]::ToBase64String([IO.File]::ReadAllBytes($key)))
   ```

3. 到 GitHub 這個環境頁面，找到 **Environment secrets → Add environment secret**。**Name 輸入（照抄，大小寫要一樣）：**

   ```
   CPU_TEST_ED25519_PRIVATE_KEY_B64
   ```

4. 在 **Value** 欄按 **Ctrl+V** 貼上（會看到一長串字，正常），**立刻**按 **Add secret**。
5. 確認 secret 清單出現這個名稱（值看不到是正常的）。

## 步驟 6：清掉剪貼簿，並刪除本機私鑰

1. 到 Windows **設定 → 系統 → 剪貼簿 → 清除剪貼簿資料 → 清除**。
2. 如果你有開過歷程：按 **Win+V**，若有釘選項目先取消釘選，再按「全部清除」。
   - 注意：只是複製別的文字蓋過去，**不等於清除**，Win+V 的歷程可能還在，請照上面兩步做。
3. **確認步驟 5 的 secret 已經顯示在 GitHub 清單上**，再貼這一段刪除本機私鑰（`.pub` 公鑰會保留）：

   ```powershell
   $key = Join-Path $env:LOCALAPPDATA 'MarkItDown-KeySetup\cpu-test-ed25519'
   Remove-Item -LiteralPath $key -ErrorAction Stop
   ```

   刪掉是預期的：之後要換金鑰時本來就會重新建立一把新的，留著私鑰檔只會多一個外洩風險。

## 步驟 7：回報給我

請回報三件事：

1. 「secret 已設定」。
2. 步驟 3 那兩行（`ssh-ed25519 AAAA…` 與 `SHA256:…`）。
3. Environment 的設定截圖（遮住任何看起來像金鑰的字串；`Required reviewers` 要能看到）。

收到後我才會開始實作簽署流程。

## 如果出錯

- 回報**發生在哪一步**，以及**錯誤畫面**；在 GitHub 的畫面，把 Value 欄遮住。
- 不要為了除錯把私鑰、Base64 字串或剪貼簿內容貼給任何人，包括我。
- 如果懷疑私鑰外洩（貼錯地方、被別人看到）：先告訴我，不要繼續做。我們會換新金鑰，並把基本包的公鑰一併更新（公鑰在程式裡，不能只改 GitHub 設定）。
