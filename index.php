<?php
/**
 * MaxSMMPanel Bot API — v3 Final
 * ================================
 * @author Qasim Ali
 */

header('Content-Type: application/json');
header('Access-Control-Allow-Origin: *');
header('Access-Control-Allow-Headers: Content-Type, X-API-Secret');

ini_set('display_errors', 0);
error_reporting(E_ALL);
ob_start();

function json_out($data) {
    while (ob_get_level() > 0) ob_end_clean();
    echo json_encode($data, JSON_UNESCAPED_UNICODE);
    exit;
}
set_exception_handler(fn($e) => json_out(['error' => 'Server error: '.$e->getMessage(), 'code' => 500]));
register_shutdown_function(function () {
    $e = error_get_last();
    if ($e && in_array($e['type'], [E_ERROR, E_PARSE, E_CORE_ERROR, E_COMPILE_ERROR]))
        json_out(['error' => 'Fatal: '.$e['message']]);
});

// ── Config ────────────────────────────────────────────────────────────────────
define('DB_HOST',     'localhost');
define('DB_NAME',     'u885053557_maxsmm');
define('DB_USER',     'u885053557_maxsmm');
define('DB_PASS',     'M@X$aL1*');
define('DB_CHARSET',  'utf8mb4');
define('API_SECRET',  'maxsmm_bot_secret_2024');
define('ADMIN_SECRET','maxsmm_admin_2024');
// Bot token used to push Telegram notifications when admin replies from panel
define('BOT_TELEGRAM_TOKEN', getenv('BOT_TOKEN') ?: '');

// ── Auth ──────────────────────────────────────────────────────────────────────
$secret   = $_SERVER['HTTP_X_API_SECRET'] ?? $_POST['secret'] ?? $_GET['secret'] ?? '';
$action   = $_POST['action'] ?? $_GET['action'] ?? '';
$is_admin = ($secret === ADMIN_SECRET);
$is_bot   = ($secret === API_SECRET);
if (!$is_admin && !$is_bot) json_out(['error' => 'Unauthorized', 'code' => 401]);

// ── DB ────────────────────────────────────────────────────────────────────────
try {
    $pdo = new PDO("mysql:host=".DB_HOST.";dbname=".DB_NAME.";charset=".DB_CHARSET, DB_USER, DB_PASS, [
        PDO::ATTR_ERRMODE            => PDO::ERRMODE_EXCEPTION,
        PDO::ATTR_DEFAULT_FETCH_MODE => PDO::FETCH_ASSOC,
        PDO::ATTR_EMULATE_PREPARES   => false,
    ]);
} catch (PDOException $e) {
    json_out(['error' => 'DB failed: '.$e->getMessage()]);
}

// ── Helpers ───────────────────────────────────────────────────────────────────
function currency_symbol($code) {
    return ['USD'=>'$','EUR'=>'€','GBP'=>'£','TRY'=>'₺','PKR'=>'₨','INR'=>'₹','BDT'=>'৳','NGN'=>'₦'][strtoupper($code ?? 'USD')] ?? '$';
}
function fmt($amount, $currency = 'USD') {
    return currency_symbol($currency) . number_format((float)$amount, 2);
}

// Read / write JSON helper files
function read_json($file) {
    return file_exists($file) ? (json_decode(file_get_contents($file), true) ?? []) : [];
}
function write_json($file, $data) {
    file_put_contents($file, json_encode($data, JSON_PRETTY_PRINT | JSON_UNESCAPED_UNICODE));
}

// Send a Telegram message from PHP (for admin-panel reply notifications)
function tg_send($chat_id, $text, $extra = []) {
    $token = BOT_TELEGRAM_TOKEN;
    if (!$token || !$chat_id) return false;
    $url  = "https://api.telegram.org/bot{$token}/sendMessage";
    $data = array_merge([
        'chat_id'    => $chat_id,
        'text'       => $text,
        'parse_mode' => 'HTML',
    ], $extra);
    $opts = ['http' => [
        'method'  => 'POST',
        'header'  => 'Content-Type: application/x-www-form-urlencoded',
        'content' => http_build_query($data),
        'timeout' => 5,
    ]];
    @file_get_contents($url, false, stream_context_create($opts));
    return true;
}

switch ($action) {

// ════════════════════════════════════════════════════════════════════════════
// AUTH
// ════════════════════════════════════════════════════════════════════════════
case 'verify_user':
    $username = trim($_POST['username'] ?? '');
    $password = trim($_POST['password'] ?? '');
    if (!$username || !$password) json_out(['error' => 'Username and password required']);

    $stmt = $pdo->prepare("SELECT client_id, name, username, email, balance, spent,
                           currency_type, register_date, login_date, password
                           FROM clients WHERE username = ? LIMIT 1");
    $stmt->execute([$username]);
    $user = $stmt->fetch();
    if (!$user) json_out(['error' => 'User not found', 'verified' => false]);

    $s  = $user['password'];
    $ok = password_verify($password, $s) || md5($password)===$s
       || hash('sha256',$password)===$s   || $password===$s;

    if ($ok) {
        $cur = $user['currency_type'] ?: 'USD';
        json_out(['verified' => true, 'user' => [
            'id'           => (int)$user['client_id'],
            'name'         => $user['name'] ?: $user['username'],
            'username'     => $user['username'],
            'email'        => $user['email'],
            'balance'      => $user['balance'],
            'balance_fmt'  => fmt($user['balance'], $cur),
            'currency'     => $cur,
            'register_date'=> $user['register_date'],
        ]]);
    } else {
        json_out(['error' => 'Wrong password', 'verified' => false]);
    }
    break;

// ════════════════════════════════════════════════════════════════════════════
// PROFILE
// ════════════════════════════════════════════════════════════════════════════
case 'get_profile':
    $uid = intval($_POST['user_id'] ?? 0);
    if (!$uid) json_out(['error' => 'user_id required']);

    $stmt = $pdo->prepare("SELECT client_id, name, username, email, balance, spent,
                           currency_type, register_date, login_date FROM clients WHERE client_id = ? LIMIT 1");
    $stmt->execute([$uid]);
    $user = $stmt->fetch();
    if (!$user) json_out(['error' => 'User not found']);

    $cur = $user['currency_type'] ?: 'USD';
    $oc  = $pdo->prepare("SELECT COUNT(*) FROM orders  WHERE client_id = ?"); $oc->execute([$uid]);
    $tc  = $pdo->prepare("SELECT COUNT(*) FROM tickets WHERE client_id = ?"); $tc->execute([$uid]);
    $pc  = $pdo->prepare("SELECT COUNT(*) FROM payments WHERE client_id = ? AND payment_status='2'"); $pc->execute([$uid]);

    json_out(['success' => true, 'user' => [
        'id'           => (int)$user['client_id'],
        'name'         => $user['name'] ?: $user['username'],
        'username'     => $user['username'],
        'email'        => $user['email'],
        'balance'      => $user['balance'],
        'balance_fmt'  => fmt($user['balance'], $cur),
        'spent'        => $user['spent'],
        'spent_fmt'    => fmt($user['spent'], $cur),
        'currency'     => $cur,
        'joined'       => $user['register_date'],
        'last_login'   => $user['login_date'],
        'order_count'  => (int)$oc->fetchColumn(),
        'ticket_count' => (int)$tc->fetchColumn(),
        'payment_count'=> (int)$pc->fetchColumn(),
    ]]);
    break;

// ════════════════════════════════════════════════════════════════════════════
// ORDERS
// ════════════════════════════════════════════════════════════════════════════
case 'get_orders':
    $uid    = intval($_POST['user_id'] ?? 0);
    $limit  = min(intval($_POST['limit'] ?? 10), 100);
    $offset = (max(intval($_POST['page'] ?? 1), 1) - 1) * $limit;
    if (!$uid) json_out(['error' => 'user_id required']);

    $stmt = $pdo->prepare("
        SELECT o.order_id, o.snap_service_name, o.order_url, o.order_quantity,
               o.order_start, o.order_remains, o.order_status, o.order_charge, o.order_create,
               s.service_name
        FROM orders o LEFT JOIN services s ON s.service_id = o.service_id
        WHERE o.client_id = ? ORDER BY o.order_create DESC LIMIT ? OFFSET ?");
    $stmt->execute([$uid, $limit, $offset]);
    $orders = $stmt->fetchAll();

    $cnt = $pdo->prepare("SELECT COUNT(*) FROM orders WHERE client_id = ?"); $cnt->execute([$uid]);
    $total = (int)$cnt->fetchColumn();

    $cu  = $pdo->prepare("SELECT currency_type FROM clients WHERE client_id = ? LIMIT 1"); $cu->execute([$uid]);
    $cur = $cu->fetchColumn() ?: 'USD';
    foreach ($orders as &$o) { $o['charge_fmt'] = fmt($o['order_charge'], $cur); }

    json_out(['success' => true, 'orders' => $orders, 'total' => $total, 'currency' => $cur]);
    break;

case 'get_order_status':
    $oid = intval($_POST['order_id'] ?? 0);
    $uid = intval($_POST['user_id']  ?? 0);
    if (!$oid) json_out(['error' => 'order_id required']);

    $sql = "SELECT o.order_id, o.snap_service_name, o.order_url, o.order_quantity,
                   o.order_start, o.order_remains, o.order_status, o.order_charge, o.order_create,
                   s.service_name
            FROM orders o LEFT JOIN services s ON s.service_id = o.service_id
            WHERE o.order_id = ?";
    $params = [$oid];
    if ($uid) { $sql .= " AND o.client_id = ?"; $params[] = $uid; }
    $sql .= " LIMIT 1";
    $stmt = $pdo->prepare($sql); $stmt->execute($params);
    $order = $stmt->fetch();
    if (!$order) json_out(['error' => 'Order not found']);

    $cur = 'USD';
    if ($uid) {
        $cu = $pdo->prepare("SELECT currency_type FROM clients WHERE client_id = ? LIMIT 1");
        $cu->execute([$uid]); $cur = $cu->fetchColumn() ?: 'USD';
    }
    $order['charge_fmt'] = fmt($order['order_charge'], $cur);
    $order['currency']   = $cur;
    json_out(['success' => true, 'order' => $order]);
    break;

// ════════════════════════════════════════════════════════════════════════════
// PAYMENTS
// ════════════════════════════════════════════════════════════════════════════
case 'get_payments':
    $uid   = intval($_POST['user_id'] ?? 0);
    $limit = min(intval($_POST['limit'] ?? 10), 100);
    if (!$uid) json_out(['error' => 'user_id required']);

    $stmt = $pdo->prepare("
        SELECT p.payment_id, p.payment_amount, p.client_balance, p.payment_status,
               p.payment_create_date, p.payment_note AS note,
               pm.methodName        AS method_name,
               pm.methodVisibleName AS method_visible,
               COALESCE(pm.methodVisibleName, pm.methodName, 'Payment') AS method_display
        FROM payments p
        LEFT JOIN paymentmethods pm ON pm.methodId = p.payment_method
        WHERE p.client_id = ? ORDER BY p.payment_create_date DESC LIMIT ?");
    $stmt->execute([$uid, $limit]);
    $payments = $stmt->fetchAll();

    $map = ['1'=>'Pending','2'=>'Complete','3'=>'Rejected'];
    foreach ($payments as &$p) {
        $p['status_label'] = $map[$p['payment_status']] ?? 'Unknown';
    }
    json_out(['success' => true, 'payments' => $payments]);
    break;

// ════════════════════════════════════════════════════════════════════════════
// SERVICES — categories (with optional case-insensitive keyword filter)
// ════════════════════════════════════════════════════════════════════════════
case 'get_categories':
    $keyword = trim($_POST['keyword'] ?? '');
    $sql = "SELECT c.category_id, c.category_name, COUNT(s.service_id) AS service_count
            FROM categories c
            LEFT JOIN services s ON s.category_id = c.category_id AND s.service_deleted = '0'
            WHERE c.category_deleted = '0'";
    $params = [];
    if ($keyword) {
        // LOWER() ensures case-insensitive match even on strict collations
        $sql .= " AND LOWER(c.category_name) LIKE LOWER(?)";
        $params[] = '%' . $keyword . '%';
    }
    $sql .= " GROUP BY c.category_id HAVING service_count > 0 ORDER BY c.category_line";
    $stmt = $pdo->prepare($sql); $stmt->execute($params);
    json_out(['success' => true, 'categories' => $stmt->fetchAll()]);
    break;

// ════════════════════════════════════════════════════════════════════════════
// SERVICES — paginated list (filter by category_id or keyword)
// ════════════════════════════════════════════════════════════════════════════
case 'get_services':
    $category_id = intval($_POST['category_id'] ?? 0);
    $keyword     = trim($_POST['keyword'] ?? '');
    $limit       = min(intval($_POST['limit'] ?? 15), 50);
    $page        = max(intval($_POST['page'] ?? 1), 1);
    $offset      = ($page - 1) * $limit;

    $where  = "WHERE s.service_deleted = '0'";
    $params = [];
    if ($category_id) { $where .= " AND s.category_id = ?"; $params[] = $category_id; }
    if ($keyword)     { $where .= " AND LOWER(c.category_name) LIKE LOWER(?)"; $params[] = '%'.$keyword.'%'; }

    $cnt = $pdo->prepare("SELECT COUNT(*) FROM services s
                          LEFT JOIN categories c ON c.category_id = s.category_id $where");
    $cnt->execute($params);
    $total = (int)$cnt->fetchColumn();
    $pages = max((int)ceil($total / $limit), 1);

    $stmt = $pdo->prepare("
        SELECT s.service_id, s.service_name, s.service_min, s.service_max,
               s.service_price AS service_rate, s.service_type,
               c.category_name, c.category_id
        FROM services s LEFT JOIN categories c ON c.category_id = s.category_id
        $where ORDER BY c.category_line, s.service_line LIMIT ? OFFSET ?");
    $stmt->execute(array_merge($params, [$limit, $offset]));

    json_out(['success' => true, 'services' => $stmt->fetchAll(),
              'total' => $total, 'page' => $page, 'pages' => $pages, 'limit' => $limit]);
    break;

// ════════════════════════════════════════════════════════════════════════════
// SERVICES — single service full detail
// ════════════════════════════════════════════════════════════════════════════
case 'get_service_detail':
    $sid = intval($_POST['service_id'] ?? 0);
    if (!$sid) json_out(['error' => 'service_id required']);

    $stmt = $pdo->prepare("
        SELECT s.service_id, s.service_name, s.service_description,
               s.service_min, s.service_max,
               s.service_price AS service_rate,
               s.service_type, s.time AS avg_time,
               s.avg_days, s.avg_hours, s.avg_minutes,
               c.category_name
        FROM services s
        LEFT JOIN categories c ON c.category_id = s.category_id
        WHERE s.service_id = ? AND s.service_deleted = '0' LIMIT 1");
    $stmt->execute([$sid]);
    $service = $stmt->fetch();
    if (!$service) json_out(['error' => 'Service not found']);
    json_out(['success' => true, 'service' => $service]);
    break;

// ════════════════════════════════════════════════════════════════════════════
// FAVOURITE SERVICES (table: favorite_services, PK columns: user_id, service_id)
// ════════════════════════════════════════════════════════════════════════════
case 'get_favourite_services':
    $uid = intval($_POST['user_id'] ?? 0);
    if (!$uid) json_out(['error' => 'user_id required']);

    $stmt = $pdo->prepare("
        SELECT s.service_id, s.service_name, s.service_min, s.service_max,
               s.service_price AS service_rate, s.service_type, c.category_name
        FROM favorite_services f
        JOIN services s ON s.service_id = f.service_id AND s.service_deleted = '0'
        LEFT JOIN categories c ON c.category_id = s.category_id
        WHERE f.user_id = ?");
    $stmt->execute([$uid]);
    json_out(['success' => true, 'services' => $stmt->fetchAll()]);
    break;

case 'toggle_favourite':
    $uid = intval($_POST['user_id']  ?? 0);
    $sid = intval($_POST['service_id'] ?? 0);
    if (!$uid || !$sid) json_out(['error' => 'user_id and service_id required']);

    $check = $pdo->prepare("SELECT id FROM favorite_services WHERE user_id = ? AND service_id = ?");
    $check->execute([$uid, $sid]);
    if ($check->fetch()) {
        $pdo->prepare("DELETE FROM favorite_services WHERE user_id = ? AND service_id = ?")->execute([$uid, $sid]);
        json_out(['success' => true, 'action' => 'removed']);
    } else {
        $pdo->prepare("INSERT INTO favorite_services (user_id, service_id) VALUES (?, ?)")->execute([$uid, $sid]);
        json_out(['success' => true, 'action' => 'added']);
    }
    break;

// ════════════════════════════════════════════════════════════════════════════
// TICKETS
// ════════════════════════════════════════════════════════════════════════════
case 'get_tickets':
    $uid = intval($_POST['user_id'] ?? 0);
    if (!$uid) json_out(['error' => 'user_id required']);

    $stmt = $pdo->prepare("
        SELECT ticket_id, subject,
               status   AS ticket_status,
               time     AS ticket_create_date,
               lastupdate_time AS ticket_update_date,
               client_new
        FROM tickets WHERE client_id = ?
        ORDER BY lastupdate_time DESC LIMIT 30");
    $stmt->execute([$uid]);
    json_out(['success' => true, 'tickets' => $stmt->fetchAll()]);
    break;

case 'get_ticket_subjects':
    $stmt = $pdo->query("SELECT subject_id, subject, content, auto_reply FROM ticket_subjects ORDER BY subject_id");
    json_out(['success' => true, 'subjects' => $stmt->fetchAll()]);
    break;

case 'create_ticket':
    $uid     = intval($_POST['user_id'] ?? 0);
    $subject = trim($_POST['subject'] ?? '');
    $img     = trim($_POST['image_url'] ?? '');
    if (!$uid)     json_out(['error' => 'user_id required']);
    if (!$subject) json_out(['error' => 'subject required']);

    $stmt = $pdo->prepare("
        INSERT INTO tickets (client_id, subject, time, lastupdate_time,
                             status, support_new, client_new, canmessage, image_url)
        VALUES (?, ?, NOW(), NOW(), 'pending', '1', '1', '2', ?)");
    $stmt->execute([$uid, $subject, $img ?: null]);
    json_out(['success' => true, 'ticket_id' => (int)$pdo->lastInsertId()]);
    break;

case 'update_ticket_status':
    if (!$is_bot && !$is_admin) json_out(['error' => 'Unauthorized']);
    $tid    = intval($_POST['ticket_id'] ?? 0);
    $status = trim($_POST['status'] ?? '');
    if (!$tid) json_out(['error' => 'ticket_id required']);
    if (!in_array($status, ['pending','answered','closed'])) json_out(['error' => 'invalid status']);

    $pdo->prepare("UPDATE tickets SET status = ?, lastupdate_time = NOW() WHERE ticket_id = ?")
        ->execute([$status, $tid]);
    json_out(['success' => true]);
    break;

// ════════════════════════════════════════════════════════════════════════════
// TICKET REPLIES
// ════════════════════════════════════════════════════════════════════════════
case 'get_ticket_replies':
    $tid = intval($_POST['ticket_id'] ?? 0);
    $uid = intval($_POST['user_id']   ?? 0);
    if (!$tid) json_out(['error' => 'ticket_id required']);

    if ($uid) {
        $chk = $pdo->prepare("SELECT ticket_id FROM tickets WHERE ticket_id = ? AND client_id = ? LIMIT 1");
        $chk->execute([$tid, $uid]);
        if (!$chk->fetch()) json_out(['error' => 'Ticket not found']);
    }

    $t = $pdo->prepare("SELECT ticket_id, subject, status, time, lastupdate_time FROM tickets WHERE ticket_id = ? LIMIT 1");
    $t->execute([$tid]);
    $ticket = $t->fetch();

    $r = $pdo->prepare("SELECT id, message, support, time, image_path FROM ticket_reply WHERE ticket_id = ? ORDER BY time ASC");
    $r->execute([$tid]);
    $replies = $r->fetchAll();

    if ($uid) {
        $pdo->prepare("UPDATE ticket_reply SET readed='2' WHERE ticket_id=? AND support='2' AND readed='1'")->execute([$tid]);
        $pdo->prepare("UPDATE tickets SET client_new='1' WHERE ticket_id=?")->execute([$tid]);
    }
    json_out(['success' => true, 'ticket' => $ticket, 'replies' => $replies]);
    break;

case 'save_ticket_reply':
    $tid    = intval($_POST['ticket_id']  ?? 0);
    $uid    = intval($_POST['client_id']  ?? 0);
    $msg    = trim($_POST['message']      ?? '');
    $img    = trim($_POST['image_path']   ?? '');
    $is_sup = ($is_admin || intval($_POST['is_admin'] ?? 0)) ? '2' : '1';

    if (!$tid) json_out(['error' => 'ticket_id required']);
    if (!$msg && !$img) json_out(['error' => 'message required']);

    $stmt = $pdo->prepare("INSERT INTO ticket_reply (ticket_id, client_id, time, support, message, image_path, readed)
                           VALUES (?, ?, NOW(), ?, ?, ?, '1')");
    $stmt->execute([$tid, $uid, $is_sup, $msg, $img ?: null]);
    $rid = (int)$pdo->lastInsertId();

    $new_status   = $is_sup==='2' ? 'answered' : 'pending';
    $support_new  = $is_sup==='2' ? '2' : '1';
    $client_new   = $is_sup==='2' ? '2' : '1';
    $pdo->prepare("UPDATE tickets SET status=?, lastupdate_time=NOW(), support_new=?, client_new=? WHERE ticket_id=?")
        ->execute([$new_status, $support_new, $client_new, $tid]);

    // ── If admin replied from panel → push Telegram notification to user ──
    if ($is_sup === '2') {
        $map_file = __DIR__ . '/ticket_telegram_map.json';
        $map      = read_json($map_file);
        $tg_id    = $map[(string)$tid] ?? null;

        if ($tg_id && BOT_TELEGRAM_TOKEN) {
            // Get ticket subject
            $ts  = $pdo->prepare("SELECT subject FROM tickets WHERE ticket_id=? LIMIT 1");
            $ts->execute([$tid]);
            $subj = $ts->fetchColumn() ?: "Ticket #{$tid}";

            tg_send($tg_id,
                "💬 <b>New Reply — Ticket #{$tid}</b>\n" .
                "📌 {$subj}\n\n" .
                "🛟 <b>Support:</b> {$msg}\n\n" .
                "<i>Open the bot to view full conversation and reply.</i>"
            );

            // Mark this reply as bot-notified
            $sent_file = __DIR__ . '/bot_notified_replies.json';
            $sent = read_json($sent_file);
            $sent[] = $rid;
            if (count($sent) > 2000) $sent = array_slice($sent, -2000);
            write_json($sent_file, $sent);
        }
    }

    json_out(['success' => true, 'reply_id' => $rid]);
    break;

// ════════════════════════════════════════════════════════════════════════════
// BOT ↔ TELEGRAM MAPPING  (ticket_id → telegram_user_id)
// Used so the background job & save_ticket_reply can notify users
// ════════════════════════════════════════════════════════════════════════════
case 'map_ticket_user':
    $tid   = intval($_POST['ticket_id']   ?? 0);
    $tg_id = intval($_POST['telegram_id'] ?? 0);
    if (!$tid || !$tg_id) json_out(['error' => 'ticket_id and telegram_id required']);

    $map_file = __DIR__ . '/ticket_telegram_map.json';
    $map      = read_json($map_file);
    $map[(string)$tid] = $tg_id;
    write_json($map_file, $map);
    json_out(['success' => true]);
    break;

// ════════════════════════════════════════════════════════════════════════════
// BACKGROUND POLLING — new admin replies not yet bot-notified
// Called every 60 s by bot's job_queue
// ════════════════════════════════════════════════════════════════════════════
case 'get_new_admin_replies':
    $map_file  = __DIR__ . '/ticket_telegram_map.json';
    $sent_file = __DIR__ . '/bot_notified_replies.json';
    $map       = read_json($map_file);
    $sent      = read_json($sent_file);

    if (empty($map)) { json_out(['success' => true, 'replies' => []]); break; }

    $ids          = array_keys($map);
    $placeholders = implode(',', array_fill(0, count($ids), '?'));

    $stmt = $pdo->prepare("
        SELECT tr.id AS reply_id, tr.ticket_id, tr.message, t.subject
        FROM ticket_reply tr
        JOIN tickets t ON t.ticket_id = tr.ticket_id
        WHERE tr.ticket_id IN ($placeholders)
          AND tr.support = '2'
        ORDER BY tr.time ASC LIMIT 50");
    $stmt->execute($ids);
    $rows = $stmt->fetchAll();

    $result = [];
    foreach ($rows as $row) {
        if (in_array($row['reply_id'], $sent)) continue;
        $result[] = [
            'reply_id'    => $row['reply_id'],
            'ticket_id'   => $row['ticket_id'],
            'telegram_id' => $map[(string)$row['ticket_id']],
            'message'     => $row['message'],
            'subject'     => $row['subject'],
        ];
    }
    json_out(['success' => true, 'replies' => $result]);
    break;

case 'mark_reply_notified':
    $rid = intval($_POST['reply_id'] ?? 0);
    if (!$rid) json_out(['error' => 'reply_id required']);

    $sent_file = __DIR__ . '/bot_notified_replies.json';
    $sent      = read_json($sent_file);
    if (!in_array($rid, $sent)) {
        $sent[] = $rid;
        if (count($sent) > 2000) $sent = array_slice($sent, -2000);
        write_json($sent_file, $sent);
    }
    json_out(['success' => true]);
    break;

// ════════════════════════════════════════════════════════════════════════════
// ADMIN — Stats
// ════════════════════════════════════════════════════════════════════════════
case 'admin_stats':
    if (!$is_admin) json_out(['error' => 'Admin only']);
    json_out([
        'success' => true,
        'clients' => [
            'total'         => (int)$pdo->query("SELECT COUNT(*) FROM clients WHERE admin_type='2'")->fetchColumn(),
            'new_this_week' => (int)$pdo->query("SELECT COUNT(*) FROM clients WHERE admin_type='2' AND register_date >= DATE_SUB(NOW(),INTERVAL 7 DAY)")->fetchColumn(),
        ],
        'orders' => [
            'total'       => (int)$pdo->query("SELECT COUNT(*) FROM orders")->fetchColumn(),
            'pending'     => (int)$pdo->query("SELECT COUNT(*) FROM orders WHERE order_status='pending'")->fetchColumn(),
            'in_progress' => (int)$pdo->query("SELECT COUNT(*) FROM orders WHERE order_status='inprogress'")->fetchColumn(),
            'completed'   => (int)$pdo->query("SELECT COUNT(*) FROM orders WHERE order_status='completed'")->fetchColumn(),
        ],
        'revenue' => [
            'total' => round((float)$pdo->query("SELECT COALESCE(SUM(payment_amount),0) FROM payments WHERE payment_status='2'")->fetchColumn(), 2),
            'today' => round((float)$pdo->query("SELECT COALESCE(SUM(payment_amount),0) FROM payments WHERE payment_status='2' AND DATE(payment_create_date)=CURDATE()")->fetchColumn(), 2),
        ],
        'tickets' => [
            'total'    => (int)$pdo->query("SELECT COUNT(*) FROM tickets")->fetchColumn(),
            'open'     => (int)$pdo->query("SELECT COUNT(*) FROM tickets WHERE status='pending'")->fetchColumn(),
            'answered' => (int)$pdo->query("SELECT COUNT(*) FROM tickets WHERE status='answered'")->fetchColumn(),
            'closed'   => (int)$pdo->query("SELECT COUNT(*) FROM tickets WHERE status='closed'")->fetchColumn(),
        ],
    ]);
    break;

// ════════════════════════════════════════════════════════════════════════════
// ADMIN — Clients
// ════════════════════════════════════════════════════════════════════════════
case 'admin_clients':
    if (!$is_admin) json_out(['error' => 'Admin only']);
    $search = '%'.($_POST['search'] ?? '').'%';
    $limit  = min(intval($_POST['limit'] ?? 20), 50);
    $offset = (max(intval($_POST['page'] ?? 1), 1) - 1) * $limit;

    $stmt = $pdo->prepare("
        SELECT c.client_id, c.client_id AS id, c.name, c.username, c.email,
               c.balance, c.spent, c.currency_type,
               c.register_date, c.register_date AS added, c.login_date, 'active' AS status,
               COUNT(DISTINCT o.order_id) AS order_count,
               COALESCE(SUM(CASE WHEN p.payment_status='2' THEN p.payment_amount ELSE 0 END),0) AS total_paid
        FROM clients c
        LEFT JOIN orders o ON o.client_id = c.client_id
        LEFT JOIN payments p ON p.client_id = c.client_id
        WHERE c.admin_type='2' AND (c.username LIKE ? OR c.email LIKE ? OR c.name LIKE ?)
        GROUP BY c.client_id ORDER BY c.register_date DESC LIMIT ? OFFSET ?");
    $stmt->execute([$search, $search, $search, $limit, $offset]);
    $clients = $stmt->fetchAll();

    $cnt = $pdo->prepare("SELECT COUNT(*) FROM clients WHERE admin_type='2' AND (username LIKE ? OR email LIKE ? OR name LIKE ?)");
    $cnt->execute([$search, $search, $search]);
    json_out(['success' => true, 'clients' => $clients, 'total' => (int)$cnt->fetchColumn()]);
    break;

// ════════════════════════════════════════════════════════════════════════════
// ADMIN — Orders
// ════════════════════════════════════════════════════════════════════════════
case 'admin_orders':
    if (!$is_admin) json_out(['error' => 'Admin only']);
    $status = $_POST['status'] ?? '';
    $limit  = min(intval($_POST['limit'] ?? 20), 50);
    $offset = (max(intval($_POST['page'] ?? 1), 1) - 1) * $limit;

    $sql = "SELECT o.order_id, o.order_id AS id,
                   o.snap_service_name, o.order_url, o.order_quantity, o.order_remains,
                   o.order_status AS status_raw,
                   CASE o.order_status
                       WHEN 'pending'    THEN 'Pending'
                       WHEN 'inprogress' THEN 'In Progress'
                       WHEN 'completed'  THEN 'Completed'
                       WHEN 'partial'    THEN 'Partial'
                       WHEN 'cancelled'  THEN 'Cancelled'
                       WHEN 'processing' THEN 'Processing'
                       ELSE o.order_status END AS status,
                   o.order_charge AS charge, o.order_create AS created_at, o.order_create AS added,
                   c.username, s.service_name
            FROM orders o
            LEFT JOIN clients c ON c.client_id = o.client_id
            LEFT JOIN services s ON s.service_id = o.service_id";
    $params = [];
    if ($status) { $sql .= " WHERE o.order_status = ?"; $params[] = $status; }
    $sql .= " ORDER BY o.order_create DESC LIMIT ? OFFSET ?";
    $params[] = $limit; $params[] = $offset;
    $stmt = $pdo->prepare($sql); $stmt->execute($params);
    json_out(['success' => true, 'orders' => $stmt->fetchAll()]);
    break;

// ════════════════════════════════════════════════════════════════════════════
// ADMIN — Payments
// ════════════════════════════════════════════════════════════════════════════
case 'admin_payments':
    if (!$is_admin) json_out(['error' => 'Admin only']);
    $limit  = min(intval($_POST['limit'] ?? 20), 50);
    $offset = (max(intval($_POST['page'] ?? 1), 1) - 1) * $limit;

    $stmt = $pdo->prepare("
        SELECT p.payment_id, p.payment_id AS id,
               p.payment_amount, p.payment_amount AS amount, p.client_balance,
               p.payment_status AS status_raw,
               CASE p.payment_status WHEN '1' THEN 'pending' WHEN '2' THEN 'complete' WHEN '3' THEN 'rejected' ELSE 'pending' END AS status,
               p.payment_create_date AS created_at, p.payment_create_date AS added,
               p.payment_note AS note, c.username,
               pm.methodName AS method_name, pm.methodVisibleName AS method_visible,
               COALESCE(pm.methodVisibleName, pm.methodName, 'Payment') AS method
        FROM payments p
        LEFT JOIN clients c ON c.client_id = p.client_id
        LEFT JOIN paymentmethods pm ON pm.methodId = p.payment_method
        ORDER BY p.payment_create_date DESC LIMIT ? OFFSET ?");
    $stmt->execute([$limit, $offset]);
    $payments = $stmt->fetchAll();

    $map = ['1'=>'Pending','2'=>'Complete','3'=>'Rejected'];
    foreach ($payments as &$p) {
        $p['status_label']   = $map[$p['status_raw']] ?? 'Unknown';
        $p['method_display'] = $p['method_visible'] ?: $p['method_name'] ?: 'Payment';
    }
    $total = $pdo->query("SELECT COUNT(*) FROM payments")->fetchColumn();
    json_out(['success' => true, 'payments' => $payments, 'total' => (int)$total]);
    break;

// ════════════════════════════════════════════════════════════════════════════
// ADMIN — Tickets
// ════════════════════════════════════════════════════════════════════════════
case 'admin_tickets':
    if (!$is_admin) json_out(['error' => 'Admin only']);
    $status = $_POST['status'] ?? '';
    $sql    = "SELECT t.ticket_id AS id, t.subject, t.status, t.time AS added,
                      t.lastupdate_time AS updated, c.username, c.email
               FROM tickets t LEFT JOIN clients c ON c.client_id = t.client_id";
    $params = [];
    if ($status) { $sql .= " WHERE t.status = ?"; $params[] = $status; }
    $sql .= " ORDER BY t.lastupdate_time DESC LIMIT 50";
    $stmt = $pdo->prepare($sql); $stmt->execute($params);
    json_out(['success' => true, 'tickets' => $stmt->fetchAll()]);
    break;

// ════════════════════════════════════════════════════════════════════════════
// CHAT LOGS
// ════════════════════════════════════════════════════════════════════════════
case 'admin_chats':
    if (!$is_admin) json_out(['error' => 'Admin only']);
    $log   = __DIR__ . '/bot_chats.json';
    $chats = file_exists($log) ? json_decode(file_get_contents($log), true) : [];
    json_out(['success' => true, 'chats' => $chats ?? []]);
    break;

case 'save_chat':
    $data  = json_decode(file_get_contents('php://input'), true) ?? [];
    $log   = __DIR__ . '/bot_chats.json';
    $chats = read_json($log);
    $tid   = $data['telegram_id'] ?? 0;
    if (!isset($chats[$tid])) $chats[$tid] = ['user_info' => [], 'messages' => []];
    $chats[$tid]['user_info']  = $data['user_info'] ?? $chats[$tid]['user_info'];
    $chats[$tid]['messages'][] = [
        'role' => $data['role'] ?? 'user',
        'text' => $data['text'] ?? '',
        'time' => date('Y-m-d H:i:s'),
    ];
    $chats[$tid]['messages'] = array_slice($chats[$tid]['messages'], -100);
    write_json($log, $chats);
    json_out(['success' => true]);
    break;

default:
    json_out(['error' => 'Unknown action: '.$action]);
}
