import React, {useEffect, useRef, useState} from 'react';
import {Alert, BackHandler, Linking, Pressable, ScrollView, StatusBar, StyleSheet, Text, View} from 'react-native';
import {SafeAreaView} from 'react-native-safe-area-context';

const ink = '#1e3251';
const paper = '#fff9ef';
const apricot = '#fde2c2';

function LinkButton({label, onPress, disabled, dark}) {
  return <Pressable accessibilityRole="button" accessibilityState={{disabled: !!disabled}}
    disabled={disabled} onPress={onPress}
    style={({pressed}) => [styles.link, dark && styles.darkButton, pressed && styles.pressed]}>
    <Text style={dark ? styles.lightLabel : styles.linkLabel}>{label}</Text>
    <Text accessible={false} style={dark ? styles.lightLabel : styles.linkLabel}>›</Text>
  </Pressable>;
}

export default function SettingsScreen({onBack, ride, api}) {
  const [review, setReview] = useState(null);
  const [checking, setChecking] = useState(false);
  const mounted = useRef(true);
  useEffect(() => {
    mounted.current = true;
    const sub = BackHandler.addEventListener('hardwareBackPress', () => { onBack(); return true; });
    return () => { mounted.current = false; sub.remove(); };
  }, [onBack]);

  async function systemSettings(open) {
    try { await open(); }
    catch { Alert.alert('Android settings', 'Open Settings on your phone to manage this permission.'); }
  }

  async function checkBooking() {
    if (checking) return;
    setChecking(true);
    try {
      const result = await api.bookingCheckpoint();
      if (mounted.current) setReview(result);
    } catch {
      if (mounted.current) setReview({error: 'Couldn’t check the previous booking. Check your connection and try again.'});
    } finally {
      if (mounted.current) setChecking(false);
    }
  }

  function confirmReview() {
    Alert.alert('Forget the saved attempt?', 'This clears Sangi’s record. Any ride in Uber stays as it is.', [
      {text: 'Keep record', style: 'cancel'},
      {text: 'Clear saved attempt', onPress: async () => {
        setChecking(true);
        try {
          await api.clearBookingCheckpoint(review.operation);
          if (mounted.current) setReview({cleared: true});
        } catch {
          if (mounted.current) setReview({error: 'The booking could not be cleared. Check Uber and review it again.'});
        } finally { if (mounted.current) setChecking(false); }
      }},
    ]);
  }

  return <SafeAreaView style={styles.screen} edges={['top', 'left', 'right']}>
    <StatusBar barStyle="dark-content" backgroundColor={apricot} />
    <ScrollView contentContainerStyle={styles.page}>
      <View style={styles.header}>
        <View style={styles.nav}>
          <Pressable accessibilityRole="button" accessibilityLabel="Back to Sangi" onPress={onBack}
            style={({pressed}) => [styles.back, pressed && styles.pressed]}>
            <Text style={styles.arrow}>‹</Text><Text style={styles.backLabel}>Back</Text>
          </Pressable>
          <Text style={styles.brand}>Sangi</Text>
        </View>
        <Text accessibilityRole="header" style={styles.title}>Settings</Text>
      </View>
      <SafeAreaView edges={['bottom']} style={styles.body}>
        <View style={styles.rideCard}>
          <View style={styles.cardHead}>
            <Text accessibilityRole="header" style={styles.cardTitle}>Uber and YouTube</Text>
            <Text style={styles.status}>{ride?.accessEnabled ? 'On' : 'Off'}</Text>
          </View>
          <Text style={styles.cardCopy}>Sangi reads the Uber quote or visible YouTube titles and controls when you ask. It sends the selected details to Gemini for your voice reply.</Text>
          <LinkButton dark label="Manage app access in Android"
            onPress={() => systemSettings(() => Linking.sendIntent('android.settings.ACCESSIBILITY_SETTINGS'))} />
        </View>
        <View style={styles.section}>
          <Text accessibilityRole="header" style={styles.sectionTitle}>Scam protection</Text>
          <Text style={styles.copy}>While a call is ringing, open the call check for a warning or tell Sangi what the caller asked for by touch. To check a message, select its text in the messaging app and share it with Sangi.</Text>
          {api.openCallCheck && <LinkButton label="Call protection settings" onPress={() => systemSettings(() => api.openCallCheck())}/>}
        </View>
        <View style={styles.section}>
          <Text accessibilityRole="header" style={styles.sectionTitle}>Pickup location</Text>
          <Text style={styles.copy}>Sangi checks your location when you ask Uber to pick you up where you are.</Text>
          <View style={styles.line}><Text style={styles.field}>Phone location</Text><Text style={styles.value}>{ride?.phoneLocationOn ? 'On' : 'Off'}</Text></View>
          {!ride?.phoneLocationOn && <LinkButton label="Open phone location settings"
            onPress={() => systemSettings(() => Linking.sendIntent('android.settings.LOCATION_SOURCE_SETTINGS'))} />}
          <View style={styles.line}><Text style={styles.field}>Precise location</Text><Text style={styles.value}>{ride?.precisePickupAllowed ? 'Allowed' : 'Off'}</Text></View>
          {!ride?.precisePickupAllowed && <LinkButton label="Manage Sangi’s permissions"
            onPress={() => systemSettings(() => Linking.openSettings())} />}
        </View>
        <View style={styles.section}>
          <Text accessibilityRole="header" style={styles.sectionTitle}>Voice</Text>
          <View style={styles.line}><Text style={styles.field}>Reply language</Text><Text style={styles.value}>Automatic</Text></View>
          <Text style={styles.copy}>Sangi follows the language you speak.</Text>
          <View style={styles.rule} />
          <View style={styles.line}><Text style={styles.field}>Microphone</Text><Text style={styles.value}>{ride?.micAllowed ? 'Allowed' : 'Off'}</Text></View>
          <Text style={styles.copy}>The mic stays on during a conversation, even when Uber is open.</Text>
          <LinkButton label="Manage microphone in Android" onPress={() => systemSettings(() => Linking.openSettings())} />
        </View>
        <View style={[styles.section, styles.lastSection]}>
          <Text accessibilityRole="header" style={styles.sectionTitle}>Previous booking</Text>
          {ride?.listening
            ? <Text style={styles.copy}>End the conversation to review your last booking.</Text>
            : <>
              <Text accessibilityLiveRegion="polite" style={styles.copy}>{review?.error ||
                (review?.pending ? 'Sangi saved an earlier booking attempt. You can ask for a new ride by voice.'
                : review?.cleared ? 'Saved attempt cleared.'
                : review ? 'No saved booking attempt.' : 'Check an earlier request if you’re unsure whether it went through.')}</Text>
              <LinkButton label={checking ? 'Checking…' : review?.pending ? 'Review saved attempt' : 'Check saved attempt'}
                disabled={checking} onPress={review?.pending ? confirmReview : checkBooking} />
            </>}
        </View>
      </SafeAreaView>
    </ScrollView>
  </SafeAreaView>;
}

const styles = StyleSheet.create({
  screen: {flex: 1, backgroundColor: apricot}, page: {flexGrow: 1, backgroundColor: apricot},
  header: {paddingHorizontal: 24, paddingTop: 10, paddingBottom: 22},
  nav: {flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center'},
  back: {flexDirection: 'row', minHeight: 48, gap: 6, alignItems: 'center', paddingRight: 14},
  arrow: {color: ink, fontSize: 30, includeFontPadding: false}, backLabel: {fontSize: 17, color: ink},
  brand: {fontFamily: 'SanghiSerif', color: ink, fontSize: 29},
  title: {fontFamily: 'SanghiSerif', fontSize: 53, color: ink, letterSpacing: -1.6, marginTop: 10, includeFontPadding: false},
  body: {flexGrow: 1, backgroundColor: paper, borderTopLeftRadius: 32, borderTopRightRadius: 32, padding: 20},
  rideCard: {backgroundColor: '#243d60', paddingHorizontal: 19, paddingVertical: 17, borderRadius: 22},
  cardHead: {flexDirection: 'row', flexWrap: 'wrap', gap: 10, justifyContent: 'space-between', alignItems: 'center'},
  cardTitle: {fontFamily: 'SanghiSerif', fontSize: 32, color: paper, includeFontPadding: false},
  status: {color: '#fff5d7', fontSize: 16, fontWeight: '600', borderRadius: 20, backgroundColor: '#415873', paddingVertical: 4, paddingHorizontal: 13},
  cardCopy: {color: '#ecf0f4', fontSize: 16, lineHeight: 23, marginTop: 9},
  link: {minHeight: 48, paddingVertical: 8, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 10},
  darkButton: {marginTop: 13, borderTopWidth: 1, borderTopColor: '#62758a', paddingBottom: 0},
  lightLabel: {fontSize: 16, fontWeight: '600', color: '#fff7db', flexShrink: 1},
  linkLabel: {fontSize: 16, fontWeight: '600', color: '#244b73', flexShrink: 1}, pressed: {opacity: .65},
  section: {paddingHorizontal: 5, marginTop: 23},
  sectionTitle: {fontFamily: 'SanghiSerif', fontSize: 30, letterSpacing: -.4, color: ink, marginBottom: 9},
  line: {flexDirection: 'row', flexWrap: 'wrap', justifyContent: 'space-between', gap: 8, alignItems: 'baseline'},
  field: {fontSize: 18, color: ink, fontWeight: '500'}, value: {fontSize: 16, color: '#38645c', fontWeight: '500'},
  copy: {fontSize: 16, color: '#485765', lineHeight: 23, marginTop: 4},
  rule: {height: 1, backgroundColor: '#e5d9c7', marginVertical: 12},
  lastSection: {borderTopWidth: 1, borderTopColor: '#e5d9c7', marginTop: 4, paddingTop: 15},
});
