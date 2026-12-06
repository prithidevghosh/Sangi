import React, { useEffect, useRef, useState } from 'react';
import {
  Alert, AppState, PermissionsAndroid, Pressable, ScrollView, StatusBar, StyleSheet, Text, TextInput, View,
} from 'react-native';
import { SafeAreaProvider, SafeAreaView } from 'react-native-safe-area-context';
import { requireNativeModule, requireNativeViewManager } from 'expo-modules-core';

const Ride = requireNativeModule('SanghiRide');
const RoutePrint = requireNativeViewManager('SanghiRide');
const ink = '#293d64';
const paper = '#faf4e8';

export default function App() {
  const [ride, setRide] = useState(null);
  const [invite, setInvite] = useState('');
  const [busy, setBusy] = useState(false);
  const handling = useRef(false);
  const inviteCode = invite.trim();
  const validInviteLength = inviteCode.length >= 16 && inviteCode.length <= 100;

  useEffect(() => {
    let mounted = true;
    let reading = false;
    async function refresh() {
      if (reading || AppState.currentState === 'background') return;
      reading = true;
      try {
        const snapshot = await Ride.status();
        if (mounted) setRide(snapshot);
      } finally {
        reading = false;
      }
    }
    refresh();
    const timer = setInterval(refresh, 700);
    const sub = AppState.addEventListener('change', state => { if (state === 'active') refresh(); });
    return () => { mounted = false; clearInterval(timer); sub.remove(); };
  }, []);

  async function talk() {
    if (handling.current) return;
    handling.current = true;
    setBusy(true);
    try {
      const current = await Ride.status();
      if (current.needsInvite) {
        if (!validInviteLength) return;
        await Ride.activate(inviteCode);
        setInvite('');
      } else if (current.listening) await Ride.endVoice();
      else if (!current.accessEnabled) await Ride.openControls(true);
      else {
        const mic = PermissionsAndroid.PERMISSIONS.RECORD_AUDIO;
        const allowed = await PermissionsAndroid.check(mic) ||
          await PermissionsAndroid.request(mic) === PermissionsAndroid.RESULTS.GRANTED;
        if (allowed) await Ride.startVoice();
        else Alert.alert('Microphone access', 'Allow microphone access in Android Settings so Sangi can hear your ride request.');
      }
      setRide(await Ride.status());
    } catch (error) {
      Alert.alert('Sangi', error.message);
    } finally {
      handling.current = false;
      setBusy(false);
    }
  }

  let hint = ride?.listening ? ride.caption : 'Ready when you are';
  if (ride?.needsInvite) {
    hint = 'Enter the full tester invite code you received to activate this phone.';
  }
  const disabled = busy || !ride || (ride.needsInvite && !validInviteLength);
  return (
    <SafeAreaProvider><SafeAreaView style={styles.screen}>
      <StatusBar barStyle="dark-content" backgroundColor={paper} />
      <ScrollView contentContainerStyle={styles.page}>
        <View style={styles.bar}>
          <Text style={styles.wordmark}>Sangi</Text>
          <Pressable accessibilityRole="button" style={styles.settings} onPress={() => Ride.openControls(false)}>
            <Text style={styles.settingsText}>Settings</Text>
          </Pressable>
        </View>
        <View style={styles.rule} />
        <Text accessibilityRole="header" style={styles.title}>Where to?</Text>
        <Text style={styles.intro}>Tell me where you’d like to go. Speak in the language you use at home.</Text>
        <View style={styles.ticket}>
          <RoutePrint style={styles.map} importantForAccessibility="no-hide-descendants" />
          <View style={styles.ticketBody}>
            <Text style={styles.ticketTitle}>Your Uber ride</Text>
            <Text style={styles.detail}>{ride?.detail || 'Say an address or a landmark. I’ll read out Uber’s matches.'}</Text>
          </View>
        </View>
        <View style={styles.footer}>
          {ride?.needsInvite && <TextInput value={invite} onChangeText={setInvite} placeholder="Tester invite code"
            accessibilityLabel="Tester invite code" autoCapitalize="none" autoCorrect={false} secureTextEntry />}
          <Text accessibilityLiveRegion="polite" style={styles.hint}>{hint}</Text>
          <Pressable disabled={disabled} accessibilityRole="button" accessibilityState={{disabled}} onPress={talk}
            style={({pressed}) => [styles.talk, disabled && styles.disabled, pressed && styles.pressed]}>
            <Text style={styles.talkText}>{ride?.needsInvite ? 'Activate this phone' : ride?.listening ? 'End voice session' : 'Talk to Sangi'}</Text>
          </Pressable>
        </View>
      </ScrollView>
    </SafeAreaView></SafeAreaProvider>
  );
}

const serif = { fontFamily: 'SanghiSerif', color: ink, includeFontPadding: false };
const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: paper },
  page: { flexGrow: 1, paddingHorizontal: 24, paddingTop: 20, paddingBottom: 26 },
  bar: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  wordmark: { ...serif, fontSize: 38 },
  settings: { minHeight: 48, paddingHorizontal: 18, justifyContent: 'center', borderWidth: 1, borderColor: '#c9c1af', borderRadius: 28 },
  settingsText: { color: ink, fontSize: 16 },
  rule: { height: StyleSheet.hairlineWidth, backgroundColor: '#aaa390', marginVertical: 22 },
  title: { ...serif, fontSize: 59 },
  intro: { color: '#525b64', fontSize: 20, lineHeight: 28, marginTop: 8 },
  ticket: { marginTop: 22, borderRadius: 18, borderWidth: 1, borderColor: '#c9c1af', backgroundColor: '#f6efdf', overflow: 'hidden' },
  map: { width: '100%', height: 145 },
  ticketBody: { padding: 18 },
  ticketTitle: { ...serif, fontSize: 28 },
  detail: { fontSize: 17, lineHeight: 24, color: '#525b64', marginTop: 7 },
  footer: { flexGrow: 1, justifyContent: 'flex-end', paddingTop: 28 },
  hint: { fontSize: 16, lineHeight: 23, color: '#525b64', marginBottom: 12 },
  talk: { minHeight: 64, borderRadius: 32, alignItems: 'center', justifyContent: 'center', backgroundColor: ink },
  pressed: { opacity: 0.8 },
  disabled: { backgroundColor: '#657080' },
  talkText: { fontSize: 22, fontWeight: '700', color: paper },
});
