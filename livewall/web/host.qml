// Fenster-Inhalt für den Hintergrund: Qt Quick statt QWebEngineView-Widget (gemessen: gleiche CPU-Last, rund 110 MB weniger Speicher).
// Python steuert über zwei Eigenschaften: src (Adresse) und cmd ("<Zähler>\n<JavaScript>").
// (Das Anhalten bei verdecktem Desktop macht die Seite selbst per livewall.setPaused: ein sichtbares Fenster lässt sich über lifecycleState nicht einfrieren.)
import QtQuick
import QtWebEngine

Item {
    id: root
    property url src: ""
    property string cmd: ""

    WebEngineView {
        id: web
        anchors.fill: parent
        url: root.src
        backgroundColor: "black"
        profile: WebEngineProfile { offTheRecord: true }      // nur im Speicher, nichts landet auf der Platte
        onContextMenuRequested: function(request) { request.accepted = true }
        onJavaScriptConsoleMessage: function(level, message, line, source) { if (message.indexOf("[lw]") === 0) host.log(message) }
        onLoadingChanged: function(info) { if (info.status === WebEngineView.LoadSucceededStatus) host.loaded() }
    }

    onCmdChanged: { var i = cmd.indexOf("\n"); if (i >= 0) web.runJavaScript(cmd.substring(i + 1)) }
}
