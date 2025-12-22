# 如何获取新群组的Chat ID

## 方法1：使用@RawDataBot（最简单）

1. 将 **@RawDataBot** 添加到你的 "Laco.ai" 群组
2. 在群组里发送任意消息
3. @RawDataBot 会自动回复，显示群组的完整信息，包括 `chat_id`
4. 复制 `chat_id`（负数，类似 `-1001234567890`）
5. 从群组移除 @RawDataBot

## 方法2：转发消息

1. 在 "Laco.ai" 群组里发送一条消息
2. 转发这条消息到 **@userinfobot**
3. Bot会回复消息的详细信息，包括 `From chat` 的 `chat_id`

## 方法3：使用Web Telegram

1. 打开 https://web.telegram.org
2. 进入 "Laco.ai" 群组
3. 查看浏览器地址栏，类似：`https://web.telegram.org/#/im?p=c1234567890_xxx`
4. `c1234567890` 中的数字就是chat_id（需要加上-100前缀和负号）
5. 例如：`c1234567890` → Chat ID: `-1001234567890`

## 配置到系统

获取chat_id后，编辑服务器上的配置文件：

```bash
# SSH到服务器
ssh -i /Users/Apple/Downloads/guangz.pem ecs-user@8.138.220.235

# 编辑配置文件
cd /home/ecs-user/lacopro
nano src/lacopro/config/.env

# 添加这一行（替换为你的chat_id）
TELEGRAM_EN_CHAT_ID=-1001234567890

# 重启服务
sudo systemctl restart lacopro-live
```
