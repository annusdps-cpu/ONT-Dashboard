package io.github.annusdpscpu.ontdashboard;

import android.app.AlarmManager;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.os.Build;
import android.os.SystemClock;

/** Schedules and posts the single restart-ready notification. */
final class RestartNotifier {

    static final String ACTION_RESTART_READY =
            "io.github.annusdpscpu.ontdashboard.RESTART_READY";

    private static final String CHANNEL_ID = "router_restart";
    private static final int NOTIFICATION_ID = 4102;

    private RestartNotifier() {}

    static void schedule(Context context, long delayMs) {
        AlarmManager manager = (AlarmManager) context.getSystemService(
                Context.ALARM_SERVICE
        );
        if (manager == null) return;
        PendingIntent pending = pendingIntent(context);
        long trigger = SystemClock.elapsedRealtime() + Math.max(0L, delayMs);
        try {
            manager.setAndAllowWhileIdle(
                    AlarmManager.ELAPSED_REALTIME_WAKEUP,
                    trigger,
                    pending
            );
        } catch (SecurityException exc) {
            // The in-app countdown remains the fallback.
        }
    }

    static void cancel(Context context) {
        AlarmManager manager = (AlarmManager) context.getSystemService(
                Context.ALARM_SERVICE
        );
        if (manager != null) manager.cancel(pendingIntent(context));
    }

    static void post(Context context) {
        if (!notificationsEnabled(context)) return;
        NotificationManager manager = (NotificationManager) context.getSystemService(
                Context.NOTIFICATION_SERVICE
        );
        if (manager == null) return;
        ensureChannel(context, manager);

        Intent intent = new Intent(context, MainActivity.class);
        intent.addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_SINGLE_TOP);
        PendingIntent open = PendingIntent.getActivity(
                context,
                0,
                intent,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE
        );

        Notification.Builder builder = Build.VERSION.SDK_INT >= Build.VERSION_CODES.O
                ? new Notification.Builder(context, CHANNEL_ID)
                : new Notification.Builder(context);
        builder.setSmallIcon(R.drawable.ic_notification)
                .setContentTitle("Router restart")
                .setContentText("The router should be back. Reconnect to Wi-Fi and sign in again.")
                .setAutoCancel(true)
                .setContentIntent(open);
        try {
            manager.notify(NOTIFICATION_ID, builder.build());
        } catch (SecurityException exc) {
            // Notifications were denied between the check and the post.
        }
    }

    static boolean notificationsEnabled(Context context) {
        NotificationManager manager = (NotificationManager) context.getSystemService(
                Context.NOTIFICATION_SERVICE
        );
        boolean enabled = manager != null && manager.areNotificationsEnabled();
        boolean permission = Build.VERSION.SDK_INT < 33
                || context.checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS)
                == PackageManager.PERMISSION_GRANTED;
        return enabled && permission;
    }

    private static void ensureChannel(Context context, NotificationManager manager) {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O) return;
        NotificationChannel channel = new NotificationChannel(
                CHANNEL_ID,
                "Router restart",
                NotificationManager.IMPORTANCE_DEFAULT
        );
        channel.setDescription("Posted when a router restart should be complete.");
        manager.createNotificationChannel(channel);
    }

    private static PendingIntent pendingIntent(Context context) {
        Intent intent = new Intent(context, RestartNotificationReceiver.class);
        intent.setAction(ACTION_RESTART_READY);
        return PendingIntent.getBroadcast(
                context,
                0,
                intent,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE
        );
    }
}
